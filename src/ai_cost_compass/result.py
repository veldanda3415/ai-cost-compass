"""Result contract: ``EstimateResult`` and ``CompareResult`` (docs/CONTRACT.md section 3).

Money is ``Decimal`` and is written to JSON as a string. Display fields are rounded half-even
to cents; ``Summary.exact_monthly`` keeps full precision.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, WithJsonSchema

from ai_cost_compass.request import QuantityNumber

CENT = Decimal("0.01")
DISCLAIMER = (
    "List prices as of the snapshot date. No negotiated discounts, committed use or credits."
)


def to_cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


Money = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d), return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "pattern": r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$"}),
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Range(_Model):
    """Low, likely and high money values (strings in JSON)."""

    low: Money
    likely: Money
    high: Money

    @classmethod
    def cents(cls, low: Decimal, likely: Decimal, high: Decimal) -> Range:
        return cls(low=to_cents(low), likely=to_cents(likely), high=to_cents(high))

    @classmethod
    def zero(cls) -> Range:
        return cls.cents(Decimal(0), Decimal(0), Decimal(0))


class RunValues(_Model):
    """A quantity per run. Not necessarily ordered: a line's quantity can be largest in the low
    run (for example cached tokens when cache share has cost direction ``down``)."""

    low: QuantityNumber
    likely: QuantityNumber
    high: QuantityNumber


class Summary(_Model):
    monthly: Range
    per_conversation: Range
    per_1000_conversations: Range
    one_time_setup: Range
    exact_monthly: Range | None = None
    currency: str = "USD"
    snapshot_date: date
    as_of: date
    unpriced_lines: int
    disclaimer: str = DISCLAIMER


class BlockTotal(_Model):
    block: str
    label: str
    low: Money
    likely: Money
    high: Money
    share_of_likely: float


Recurrence = Literal["monthly", "one_time"]
QuantitySource = Literal["template", "preset", "user", "derived"]
Origin = Literal["curated", "catalog", "derived"]


class CostLine(_Model):
    block: str
    item: str
    label: str
    quantity: RunValues
    unit: str
    rate_id: str
    rate: Money | None
    rate_unit: str
    free_tier_used: RunValues
    cost: Range
    recurrence: Recurrence
    quantity_source: QuantitySource
    origin: Origin
    source_url: str | None
    verified_on: date | None
    priced: bool


class Driver(_Model):
    item: str
    block: str
    monthly_swing: Money | None
    note: str


class BiggestLine(_Model):
    item: str
    block: str
    label: str
    likely: Money


class WarningCode(StrEnum):
    rate_changes_soon = "rate_changes_soon"
    long_context = "long_context"
    quantity_out_of_bounds = "quantity_out_of_bounds"
    catalog_match_by_name = "catalog_match_by_name"
    unpriced_rates = "unpriced_rates"
    estimated_network_overhead = "estimated_network_overhead"
    wide_range = "wide_range"


class Warning(_Model):  # noqa: A001 - the contract names this model "Warning"
    code: WarningCode
    message: str
    rate_ids: list[str] = Field(default_factory=list)
    items: list[str] = Field(default_factory=list)


class EstimateResult(_Model):
    summary: Summary
    blocks: list[BlockTotal]
    lines: list[CostLine]
    drivers: list[Driver] = Field(default_factory=list)
    biggest_line: BiggestLine | None = None
    warnings: list[Warning] = Field(default_factory=list)
    echo: dict[str, Any] = Field(default_factory=dict)


class ChangedLine(_Model):
    block: str
    item: str
    rate_id: str
    before: Money
    after: Money


class VariantResult(_Model):
    name: str
    rank: int
    monthly: Range
    one_time_setup: Range
    delta: Range
    unpriced_lines: int
    changed_lines: list[ChangedLine] = Field(default_factory=list)


class CompareResult(_Model):
    base: VariantResult
    variants: list[VariantResult]
    currency: str = "USD"
    snapshot_date: date
    as_of: date
    disclaimer: str = DISCLAIMER
