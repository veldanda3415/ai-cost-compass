"""Rate records and the snapshot that bundles them (docs/COST_MODEL.md section 1)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

from ai_cost_compass.request import to_decimal

Family = Literal[
    "model_tokens", "grounding", "knowledge", "data", "compute", "network", "operations", "extra"
]
Origin = Literal["curated", "catalog"]


def _optional_decimal(value: object) -> Decimal | None:
    return None if value is None else to_decimal(value)


# Prices are stored as strings in JSON so no precision is lost.
Price = Annotated[
    Decimal | None,
    BeforeValidator(_optional_decimal),
    PlainSerializer(lambda d: None if d is None else str(d), when_used="json"),
]
Amount = Annotated[
    Decimal,
    BeforeValidator(to_decimal),
    PlainSerializer(lambda d: str(d), when_used="json"),
]
OptionalAmount = Annotated[
    Decimal | None,
    BeforeValidator(_optional_decimal),
    PlainSerializer(lambda d: None if d is None else str(d), when_used="json"),
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PriceTier(_Model):
    """A tier of a tiered price. ``from``/``to`` are in the rate's ``unit``; the price is per
    ``unit_size`` of that unit, like ``price_usd``."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    start: Amount = Field(alias="from")
    end: OptionalAmount = Field(default=None, alias="to")
    price_usd: Price = None


class FreeTier(_Model):
    """A monthly free allowance. ``quantity`` is null until the catalog or the page gives it."""

    quantity: OptionalAmount = None
    unit: str
    scope: Literal["account", "project", "billing_account"] = "billing_account"
    period: Literal["month"] = "month"
    notes: str | None = None


class CatalogMatch(_Model):
    """How the snapshot builder finds the Billing Catalog SKU for a curated row.

    ``unit`` is the SKU's unit as the catalog client names it (``count``, ``hours``, ``MiB``
    ...) when it differs from the row's unit. ``per_unit`` is how many of those SKU units make
    one row unit: 1,024 for a SKU priced per MiB on a row priced per GiB, 1,000 for a SKU priced
    per mCPU-hour on a row priced per vCPU-hour.
    """

    service: str
    description: str  # regular expression matched against the SKU description
    region: str | None = None
    unit: str | None = None
    per_unit: Amount = Decimal(1)
    note: str | None = None  # why this SKU was chosen, for the reviewer


class RateRecord(_Model):
    id: str
    provider: str = "gcp"
    family: Family
    product: str
    model: str | None = None
    dimension: str
    tier: Literal["standard", "priority", "flex_batch", "none"] = "none"
    endpoint: Literal["global", "regional", "none"] = "none"
    region: str | None = None
    # Models whose price changes with prompt length have a short (le_*) and a long (gt_*) row;
    # the threshold is in context_threshold_tokens.
    context_band: Literal[
        "le_100k", "gt_100k", "le_200k", "gt_200k", "le_272k", "gt_272k", "none"
    ] = "none"
    context_threshold_tokens: int | None = None
    unit: str
    unit_size: Amount = Decimal(1)
    price_usd: Price = None
    tiers: list[PriceTier] | None = None
    free_tier: FreeTier | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    source_url: str | None = None
    verified_on: date | None = None
    verified_by: str | None = None
    notes: str | None = None
    origin: Origin = "curated"
    sku_id: str | None = None
    # Catalog rows: the service display name, SKU description and regions.
    service: str | None = None
    description: str | None = None
    regions: list[str] = Field(default_factory=list)
    # Curated rows only: price this row from a Billing Catalog SKU when one matches.
    prefer: Literal["curated", "catalog"] = "curated"
    catalog_match: CatalogMatch | None = None

    @property
    def is_priced(self) -> bool:
        if self.tiers:
            return all(tier.price_usd is not None for tier in self.tiers)
        return self.price_usd is not None

    def in_effect(self, as_of: date) -> bool:
        if self.effective_from is not None and as_of < self.effective_from:
            return False
        return not (self.effective_to is not None and as_of >= self.effective_to)


class Snapshot(_Model):
    snapshot_date: date
    provider: str = "gcp"
    rates: list[RateRecord]
    catalog: list[RateRecord] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class CuratedFile(_Model):
    """One ``rates/<provider>/<name>.yaml`` file."""

    rates: list[RateRecord]
