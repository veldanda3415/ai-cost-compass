"""Build the price snapshot from curated rates plus Billing Catalog SKUs (build time only)."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from ai_cost_compass.pricing.models import CuratedFile, RateRecord, Snapshot

NOT_CURATED = {"catalog_services.yaml"}


class StrictBuildError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        listing = "\n".join(f"  - {p}" for p in problems)
        super().__init__(
            f"{len(problems)} problems in curated rows (strict mode):\n{listing}\n"
            "Fill and verify them (task H1), or build with --allow-unpriced."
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
        sku = matches[0]
        if sku.unit != row.unit:
            notes.append(
                f"{row.id}: matched SKU {sku.sku_id} has unit {sku.unit}, row has {row.unit}; "
                "kept curated row"
            )
            out.append(row)
            continue
        out.append(
            row.model_copy(
                update={
                    "price_usd": sku.price_usd,
                    "tiers": sku.tiers,
                    "unit_size": sku.unit_size,
                    "sku_id": sku.sku_id,
                    "verified_on": sku.verified_on,
                    "verified_by": sku.verified_by,
                    "source_url": row.source_url,
                    "notes": f"Priced from Billing Catalog SKU {sku.sku_id} ({sku.description})",
                }
            )
        )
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
) -> tuple[Snapshot, list[str]]:
    """Merge curated rows and catalog rows into a ``Snapshot``.

    Returns the snapshot and build notes. In strict mode any gap raises ``StrictBuildError``.
    """
    catalog = sorted(catalog or [], key=lambda r: r.id)
    curated, notes = price_from_catalog(load_curated(rates_dir), catalog)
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
