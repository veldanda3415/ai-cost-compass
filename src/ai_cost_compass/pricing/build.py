"""Build the price snapshot from curated rates plus Billing Catalog SKUs (build time only)."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml

from ai_cost_compass.pricing.models import CuratedFile, FreeTier, PriceTier, RateRecord, Snapshot
from ai_cost_compass.units import convert

NOT_CURATED = {"catalog_services.yaml"}


class StrictBuildError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        listing = "\n".join(f"  - {p}" for p in problems)
        super().__init__(
            f"{len(problems)} problems in curated rows (strict mode):\n{listing}\n"
            "Run scripts/refresh_rates.py, fill them from the pricing page, "
            "or build with --allow-unpriced."
        )


def load_curated(rates_dir: Path) -> list[RateRecord]:
    rows: list[RateRecord] = []
    for path in sorted(rates_dir.glob("*.yaml")):
        if path.name in NOT_CURATED:
            continue
        rows.extend(CuratedFile.model_validate(yaml.safe_load(path.read_text())).rates)
    return rows


def match_catalog(row: RateRecord, catalog: list[RateRecord]) -> list[RateRecord]:
    match = row.catalog_match
    if match is None:
        return []
    pattern = re.compile(match.description)
    return [
        sku
        for sku in catalog
        if sku.service == match.service
        and sku.description is not None
        and pattern.search(sku.description)
        and (match.region is None or match.region in sku.regions)
    ]


def _clean(value: Decimal) -> Decimal:
    """Drop trailing zeros without switching to exponent notation (3E-7 * 1e6 -> 0.3)."""
    normal = value.normalize()
    return normal.quantize(Decimal(1)) if normal == normal.to_integral_value() else normal


def catalog_update(row: RateRecord, sku: RateRecord) -> dict[str, object] | str:
    """The fields that price ``row`` from ``sku``, or the reason it cannot.

    The SKU price is converted to the row's unit and ``unit_size``. A first tier priced at
    zero is the catalog's way of writing a free allowance; it becomes the row's free tier, so
    the engine does not count it twice, and the remaining tiers start at zero.
    """
    match = row.catalog_match
    assert match is not None
    expected_unit = match.unit or row.unit
    if sku.unit != expected_unit:
        return f"matched SKU {sku.sku_id} has unit {sku.unit}, expected {expected_unit}"
    if not sku.is_priced:
        return f"matched SKU {sku.sku_id} has no price in the catalog"

    def to_row_price(price: Decimal | None) -> Decimal:
        return _clean((price or Decimal(0)) * match.per_unit * row.unit_size / sku.unit_size)

    def to_row_quantity(amount: Decimal) -> Decimal:
        return _clean(amount / match.per_unit)

    update: dict[str, object] = {
        "sku_id": sku.sku_id,
        "verified_on": sku.verified_on,
        "verified_by": sku.verified_by,
        "notes": f"Priced from Billing Catalog SKU {sku.sku_id} ({sku.description})",
    }
    tiers = sorted(sku.tiers or [], key=lambda t: t.start)
    free = Decimal(0)
    if tiers and not tiers[0].price_usd and tiers[0].end is not None:
        free = to_row_quantity(tiers[0].end)
        tiers = tiers[1:]
    if not tiers:
        update.update(price_usd=to_row_price(sku.price_usd), tiers=None)
    elif len(tiers) == 1:
        update.update(price_usd=to_row_price(tiers[0].price_usd), tiers=None)
    else:
        update["price_usd"] = None
        update["tiers"] = [
            PriceTier.model_validate(
                {
                    "from": to_row_quantity(t.start) - free,
                    "to": None if t.end is None else to_row_quantity(t.end) - free,
                    "price_usd": to_row_price(t.price_usd),
                }
            )
            for t in tiers
        ]
    if free:
        if row.free_tier is not None:
            quantity = _clean(convert(free, row.unit, row.free_tier.unit))
            update["free_tier"] = row.free_tier.model_copy(update={"quantity": quantity})
        else:
            update["free_tier"] = FreeTier(
                quantity=free, unit=row.unit, notes="first catalog tier is free"
            )
    return update


def price_from_catalog(
    rows: list[RateRecord], catalog: list[RateRecord]
) -> tuple[list[RateRecord], list[str]]:
    """Price ``prefer: catalog`` rows from their matched SKU. Returns rows and notes."""
    out: list[RateRecord] = []
    notes: list[str] = []
    for row in rows:
        if row.prefer != "catalog" or not catalog:
            out.append(row)
            continue
        matches = match_catalog(row, catalog)
        if len(matches) != 1:
            notes.append(f"{row.id}: catalog match found {len(matches)} SKUs; kept curated row")
            out.append(row)
            continue
        update = catalog_update(row, matches[0])
        if isinstance(update, str):
            notes.append(f"{row.id}: {update}; kept curated row")
            out.append(row)
            continue
        out.append(row.model_copy(update=update))
    return out, notes


def gaps_of(rows: list[RateRecord]) -> list[str]:
    """Curated rows that are not ready: no price, no source, or not verified."""
    problems = []
    for row in rows:
        if not row.is_priced:
            problems.append(f"{row.id}: price is null")
        elif row.verified_on is None or not row.verified_by:
            problems.append(f"{row.id}: price is not verified (verified_on/verified_by)")
        if not row.source_url:
            problems.append(f"{row.id}: source_url is missing")
        if row.free_tier is not None and row.free_tier.quantity is None:
            problems.append(f"{row.id}: free tier quantity is null")
    return problems


def build_snapshot(
    rates_dir: Path,
    *,
    catalog: list[RateRecord] | None = None,
    snapshot_date: date,
    strict: bool = True,
    provider: str = "gcp",
    reprice: bool = True,
) -> tuple[Snapshot, list[str]]:
    """Merge curated rows and catalog rows into a ``Snapshot``.

    Returns the snapshot and build notes. In strict mode any gap raises ``StrictBuildError``.
    With ``reprice=False`` the catalog rows are bundled as they are and the curated rows keep
    the prices in their files (an offline build that carries over an earlier catalog).
    """
    catalog = sorted(catalog or [], key=lambda r: r.id)
    if reprice:
        curated, notes = price_from_catalog(load_curated(rates_dir), catalog)
    else:
        curated, notes = load_curated(rates_dir), []
    gaps = gaps_of(curated)
    if strict and gaps:
        raise StrictBuildError(gaps)
    rates = sorted(curated, key=lambda r: (r.id, r.effective_from or date.min))
    snapshot = Snapshot(
        snapshot_date=snapshot_date, provider=provider, rates=rates, catalog=catalog, gaps=gaps
    )
    return snapshot, notes


def write_snapshot(snapshot: Snapshot, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = snapshot.model_dump_json(indent=1, exclude_defaults=False)
    path.write_text(text + "\n", encoding="utf-8")
