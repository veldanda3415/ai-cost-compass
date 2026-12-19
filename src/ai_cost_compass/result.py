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
    def places(cls, low: Decimal, likely: Decimal, high: Decimal, places: int) -> Range:
        """Rounded half-even to ``places`` decimals, for per-unit figures smaller than a cent."""
        step = Decimal(1).scaleb(-places)
        return cls(
            low=low.quantize(step, rounding=ROUND_HALF_EVEN),
            likely=likely.quantize(step, rounding=ROUND_HALF_EVEN),
            high=high.quantize(step, rounding=ROUND_HALF_EVEN),
        )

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
    #: what the provider covers, from its options file
    scope: str | None = None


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
    rate_fallback = "rate_fallback"


class Warning(_Model):  # noqa: A001 - the contract names this model "Warning"
    code: WarningCode
    message: str
    rate_ids: list[str] = Field(default_factory=list)
    items: list[str] = Field(default_factory=list)


class Assumption(_Model):
    """One thing the estimate rests on, with a sentence a reader can check. ``value`` holds a
    quantity's low, likely and high; ``text`` holds a chosen name (a model, a region)."""

    item: str
    block: str
    label: str
    value: RunValues | None = None
    text: str | None = None
    unit: str | None = None
    source: QuantitySource
    preset: str | None = None  # the dropdown and value that set it, when source is preset
    sentence: str


class EstimateResult(_Model):
    summary: Summary
    blocks: list[BlockTotal]
    lines: list[CostLine]
    assumptions: list[Assumption] = Field(default_factory=list)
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
    #: for a variant, only the assumptions that differ from the base's
    assumptions: list[Assumption] = Field(default_factory=list)


class CompareResult(_Model):
    base: VariantResult
    variants: list[VariantResult]
    #: the base's assumptions; each variant lists only the ones it changes
    assumptions: list[Assumption] = Field(default_factory=list)
    currency: str = "USD"
    snapshot_date: date
    as_of: date
    disclaimer: str = DISCLAIMER
    scope: str | None = None


QUALITY_NOTE = (
    "This ranks cost only. It does not judge answer quality: check each model on your own "
    "evaluation set before choosing one."
)


class ModelRow(_Model):
    model: str  # as asked for: a model id, an alias or a <family>:<tier>
    model_id: str
    label: str
    family: str | None
    tiers: list[str] = Field(default_factory=list)  # every <family>:<tier> this model is
    rank: int
    monthly: Range
    per_turn: Range  # rounded to 1/100 of a cent
    per_conversation: Range
    delta: Range  # against the first model in the list
    unpriced_lines: int
    warnings: list[WarningCode] = Field(default_factory=list)
    #: only the assumptions that are not shared by every row
    assumptions: list[Assumption] = Field(default_factory=list)


class SkippedModel(_Model):
    model: str
    reason: str


class CompareModelsResult(_Model):
    rows: list[ModelRow]
    skipped: list[SkippedModel] = Field(default_factory=list)
    first_model: str
    #: assumptions every row shares; each row lists only its own
    assumptions: list[Assumption] = Field(default_factory=list)
    quality_assessed: Literal[False] = False
    quality_note: str = QUALITY_NOTE
    currency: str = "USD"
    snapshot_date: date
    as_of: date
    disclaimer: str = DISCLAIMER
    scope: str | None = None


class SizeEstimate(_Model):
    """One company size in a quick estimate."""

    size: str
    label: str
    description: str
    #: the data platform the size assumes, or why it adds none for this template
    data_summary: str
    conversations_per_day: RunValues
    monthly: Range
    per_conversation: Range
    one_time_setup: Range
    blocks: list[BlockTotal]
    unpriced_lines: int
    #: the full request this size was priced with, to change and send to estimate
    request: dict[str, Any]


class CheaperVersion(_Model):
    """A change tried on the reference size that lowers the likely monthly total."""

    name: str
    monthly: Range
    #: how much lower than the reference size, as a positive amount
    saving: Range


class QuickEstimateResult(_Model):
    """A use case in words, priced at every company size (docs/CONTRACT.md section 3.4).

    ``answer_markdown`` is the whole answer, written by the server so every client shows the
    same thing; clients show it as it is.
    """

    use_case: str
    template: str
    template_label: str
    template_description: str
    #: the words of the use case that matched the template's keywords; empty when none did
    matched_keywords: list[str] = Field(default_factory=list)
    template_source: Literal["user", "keywords", "default"]
    sizes: list[SizeEstimate]
    reference_size: str
    cheaper_versions: list[CheaperVersion] = Field(default_factory=list)
    #: the reference size's assumptions
    assumptions: list[Assumption] = Field(default_factory=list)
    biggest_line: BiggestLine | None = None
    not_included: list[str] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)
    currency: str = "USD"
    snapshot_date: date
    as_of: date
    disclaimer: str = DISCLAIMER
    scope: str | None = None
    answer_markdown: str
