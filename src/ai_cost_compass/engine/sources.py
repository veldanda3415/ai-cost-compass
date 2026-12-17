"""``pricing_sources()``: what the snapshot holds and where its prices come from."""

from __future__ import annotations

from collections import Counter
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.result import DISCLAIMER


class PricingSources(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    snapshot_date: date
    rate_count: int
    catalog_sku_count: int
    counts_by_family: dict[str, int]
    counts_by_origin: dict[str, int]
    unpriced_count: int
    source_pages: list[str]
    gaps: list[str] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER


def pricing_sources(store: RateStore | None = None) -> PricingSources:
    store = store or load_snapshot()
    snapshot = store.snapshot
    rows = snapshot.rates
    by_family = Counter(row.family for row in rows)
    by_origin = Counter(row.origin for row in rows)
    by_origin["catalog"] += len(snapshot.catalog)
    if snapshot.catalog:
        by_family["extra"] += len(snapshot.catalog)
    pages = sorted({row.source_url for row in rows if row.source_url})
    return PricingSources(
        provider=snapshot.provider,
        snapshot_date=snapshot.snapshot_date,
        rate_count=len(rows),
        catalog_sku_count=len(snapshot.catalog),
        counts_by_family=dict(sorted(by_family.items())),
        counts_by_origin=dict(sorted(by_origin.items())),
        unpriced_count=sum(1 for row in rows if not row.is_priced),
        source_pages=pages,
        gaps=list(snapshot.gaps),
    )
