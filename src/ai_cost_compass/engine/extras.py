"""Added services: price ``extras`` from Billing Catalog SKUs (docs/COST_MODEL.md 3.6)."""

from __future__ import annotations

import difflib
from decimal import Decimal

from ai_cost_compass.engine.catalog_search import normalise
from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.pricing.models import RateRecord
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.request import ExtraService
from ai_cost_compass.resolve import (
    EXTRAS_BLOCK,
    PendingWarning,
    ResolvedRequest,
    ResolveError,
    extra_item,
)
from ai_cost_compass.units import UnitError, convert


class ExtraNotFound(ResolveError):
    pass


def _unit_ok(sku_unit: str, unit: str) -> bool:
    try:
        convert(Decimal(1), unit, sku_unit)
    except UnitError:
        return False
    return True


def _service_matches(wanted: str, service: str) -> bool:
    a, b = normalise(wanted), normalise(service)
    return bool(a) and (a == b or a in b or b in a)


def match_by_name(extra: ExtraService, catalog: list[RateRecord]) -> RateRecord:
    """Best SKU for a service name and unit; raises ``ExtraNotFound`` listing close services."""
    candidates = [
        row
        for row in catalog
        if _service_matches(extra.catalog_service, row.service or row.product)
        and _unit_ok(row.unit, extra.unit)
    ]
    if not candidates:
        services = sorted({row.service or row.product for row in catalog})
        close = difflib.get_close_matches(extra.catalog_service, services, n=5, cutoff=0.3)
        same_service = [
            row for row in catalog if _service_matches(extra.catalog_service, row.service or "")
        ]
        detail = (
            f"; that service has SKUs in units {sorted({r.unit for r in same_service})}"
            if same_service
            else ""
        )
        hint = f"; closest services: {', '.join(close)}" if close else ""
        raise ExtraNotFound(
            f"no catalog SKU for service {extra.catalog_service!r} with unit {extra.unit!r}"
            f"{detail}{hint}"
        )

    def rank(row: RateRecord) -> tuple:
        service = row.service or row.product
        return (
            row.unit != extra.unit,
            -difflib.SequenceMatcher(
                None, normalise(extra.catalog_service), normalise(service)
            ).ratio(),
            row.sku_id or row.id,
        )

    return sorted(candidates, key=rank)[0]


def unfetched_rate(extra: ExtraService, index: int) -> RateRecord:
    return RateRecord(
        id=f"gcp.catalog.unfetched.{index}",
        family="extra",
        product=extra.catalog_service,
        dimension="usage",
        unit=extra.unit,
        price_usd=None,
        notes=(
            "The bundled snapshot has no Billing Catalog section yet; build it with "
            "GCP_PRICING_API_KEY set to price added services."
        ),
        origin="catalog",
        service=extra.catalog_service,
    )


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> tuple[list[BillableLine], list[PendingWarning], dict[str, RateRecord]]:
    """Billable lines for the extras, pending warnings, and rate rows not in the snapshot."""
    lines: list[BillableLine] = []
    warnings: list[PendingWarning] = []
    overrides: dict[str, RateRecord] = {}
    catalog = snapshot.catalog_skus()
    for index, extra in enumerate(resolved.extras):
        item = extra_item(index)
        sku = snapshot.catalog_sku(extra.sku_id) if extra.sku_id else None
        if sku is None and not catalog:
            row = unfetched_rate(extra, index)
            overrides[row.id] = row
        elif sku is None:
            row = match_by_name(extra, catalog)
            reason = f"SKU {extra.sku_id!r} is not in the catalog; " if extra.sku_id else ""
            warnings.append(
                PendingWarning(
                    code="catalog_match_by_name",
                    message=(
                        f"{reason}{extra.catalog_service} was matched by name to SKU "
                        f"{row.sku_id} ({row.description}). Check it with search_catalog."
                    ),
                    items=[item],
                    rate_ids=[row.id],
                )
            )
        else:
            row = sku
        label = f"{row.service or extra.catalog_service}: {row.description or 'added service'}"
        quantity = values.get(item, Decimal(0))
        if quantity > 0:
            lines.append(
                BillableLine(
                    block=EXTRAS_BLOCK,
                    item=item,
                    label=label,
                    rate_id=row.id,
                    quantity=quantity,
                    unit=extra.unit,
                    recurrence="monthly",
                    quantity_source="user",
                    origin="catalog",
                )
            )
    return lines, warnings, overrides
