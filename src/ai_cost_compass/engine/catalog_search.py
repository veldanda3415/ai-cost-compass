"""Search the snapshot's Billing Catalog section by service name and SKU description."""

from __future__ import annotations

import difflib
import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from ai_cost_compass.pricing.models import RateRecord
from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.result import Money

_TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def normalise(text: str) -> str:
    return "".join(tokens(text))


class CatalogHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_id: str
    service: str
    description: str
    unit: str
    unit_size: Money
    rate: Money | None
    tiered: bool
    regions: list[str] = Field(default_factory=list)
    source: str | None


class CatalogSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    snapshot_date: date
    catalog_size: int
    hits: list[CatalogHit]
    note: str | None = None


def hit_of(row: RateRecord) -> CatalogHit:
    rate = row.price_usd
    if rate is None and row.tiers:
        rate = next((t.price_usd for t in row.tiers if t.price_usd), None)
    return CatalogHit(
        sku_id=row.sku_id or row.id,
        service=row.service or row.product,
        description=row.description or "",
        unit=row.unit,
        unit_size=row.unit_size,
        rate=rate,
        tiered=bool(row.tiers),
        regions=list(row.regions),
        source=row.source_url,
    )


def score(query: str, row: RateRecord) -> tuple[int, float]:
    """Token overlap with the service name and description, then a difflib ratio."""
    query_tokens = set(tokens(query))
    service = row.service or row.product
    haystack = set(tokens(f"{service} {row.description or ''}"))
    overlap = len(query_tokens & haystack)
    if overlap == 0 and normalise(query) and normalise(query) in normalise(service):
        overlap = 1
    ratio = difflib.SequenceMatcher(
        None, " ".join(tokens(query)), " ".join(tokens(f"{service} {row.description or ''}"))
    ).ratio()
    return overlap, ratio


def ranked(text: str, rows: list[RateRecord]) -> list[RateRecord]:
    scored = [(score(text, row), row) for row in rows]
    scored = [(s, row) for s, row in scored if s[0] > 0]
    scored.sort(key=lambda item: (-item[0][0], -item[0][1], item[1].sku_id or item[1].id))
    return [row for _, row in scored]


def search(text: str, limit: int = 10, store: RateStore | None = None) -> CatalogSearchResult:
    store = store or load_snapshot()
    catalog = store.catalog_skus()
    limit = max(1, min(limit, 100))
    note = None
    if not catalog:
        note = (
            "This snapshot has no Billing Catalog section yet; it is added when the snapshot "
            "is built with GCP_PRICING_API_KEY set."
        )
    hits = [hit_of(row) for row in ranked(text, catalog)[:limit]]
    return CatalogSearchResult(
        query=text,
        snapshot_date=store.snapshot_date,
        catalog_size=len(catalog),
        hits=hits,
        note=note,
    )
