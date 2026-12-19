"""Request contract: ``EstimateRequest`` and its parts (docs/CONTRACT.md section 1).

Validation of dropdown values and advanced item ids happens in the resolver, because the
allowed values depend on the provider's options file.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    WithJsonSchema,
    field_validator,
    model_validator,
)

SUPPORTED_SCHEMA_MAJOR = 1
SUPPORTED_CURRENCIES = ("USD",)

TemplateName = Literal[
    "support_chatbot",
    "workflow_operator",
    "research_analyst",
    "multi_agent_orchestrator",
    "batch_extraction",
    "document_qa",
    "coding_assistant",
    "text_to_sql",
    "voice_agent",
    "content_generation",
    "custom",
]
#: Company sizes. Each provider's options file says what a size sets (traffic, data platform).
SizeName = Literal["small", "mid", "large"]
SIZE_NAMES: tuple[str, ...] = ("small", "mid", "large")
BLOCK_IDS: tuple[str, ...] = ("ai_models", "knowledge", "data", "compute", "network_ops")


def to_decimal(value: Any) -> Decimal:
    """Convert a JSON number (or numeric string) to ``Decimal`` without float noise."""
    if isinstance(value, bool):
        raise ValueError("a boolean is not a number")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    if isinstance(value, str):
        try:
            return Decimal(value.strip())
        except InvalidOperation as exc:
            raise ValueError(f"not a number: {value!r}") from exc
    raise ValueError(f"not a number: {value!r}")


def decimal_to_json_number(value: Decimal) -> int | float:
    """Quantities are written as JSON numbers: integers stay integers."""
    if value == value.to_integral_value():
        return int(value)
    return float(value)


QuantityNumber = Annotated[
    Decimal,
    BeforeValidator(to_decimal),
    PlainSerializer(decimal_to_json_number, when_used="json"),
    WithJsonSchema({"type": "number", "minimum": 0}),
]

_RANGE_OBJECT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "low": {"type": "number", "minimum": 0},
        "likely": {"type": "number", "minimum": 0},
        "high": {"type": "number", "minimum": 0},
    },
    "required": ["low", "likely", "high"],
    "additionalProperties": False,
}


class QuantityRange(BaseModel):
    """A usage quantity with a cheap, likely and costly end. Always ``Decimal``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    low: QuantityNumber
    likely: QuantityNumber
    high: QuantityNumber

    @model_validator(mode="before")
    @classmethod
    def _from_number(cls, data: Any) -> Any:
        if isinstance(data, int | float | Decimal | str) and not isinstance(data, bool):
            number = to_decimal(data)
            return {"low": number, "likely": number, "high": number}
        return data

    @model_validator(mode="after")
    def _check_order(self) -> QuantityRange:
        for name in ("low", "likely", "high"):
            if getattr(self, name) < 0:
                raise ValueError(f"quantity {name} must be non-negative")
        if not (self.low <= self.likely <= self.high):
            raise ValueError(
                f"quantity must satisfy low <= likely <= high "
                f"(got low={self.low}, likely={self.likely}, high={self.high})"
            )
        return self

    @classmethod
    def of(cls, value: Any) -> QuantityRange:
        return cls.model_validate(value)

    @property
    def has_spread(self) -> bool:
        return self.low != self.high


# A ``Quantity`` is a plain number or ``{low, likely, high}``; both normalise to QuantityRange.
Quantity = Annotated[
    QuantityRange,
    WithJsonSchema({"anyOf": [{"type": "number", "minimum": 0}, _RANGE_OBJECT_SCHEMA]}),
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdvancedItem(StrictModel):
    """An advanced item from a block's list in the options file.

    ``quantity`` is required for quantity items. Choice items (such as ``model.endpoint``)
    take their value from ``attributes["value"]`` and may omit ``quantity``.
    """

    item: str
    quantity: Quantity | None = None
    unit: str | None = None
    attributes: dict[str, str] | None = None


class BlockInput(StrictModel):
    preset: dict[str, str] = Field(default_factory=dict)
    advanced: list[AdvancedItem] = Field(default_factory=list)


class Blocks(StrictModel):
    ai_models: BlockInput | None = None
    knowledge: BlockInput | None = None
    data: BlockInput | None = None
    compute: BlockInput | None = None
    network_ops: BlockInput | None = None

    def get(self, block_id: str) -> BlockInput | None:
        return getattr(self, block_id)


class Workload(StrictModel):
    template: TemplateName = "support_chatbot"
    #: Company size: sets conversations per day and the data platform together (between the
    #: template and the request). Anything set in the request still wins.
    size: SizeName | None = None
    conversations_per_day: Quantity | None = None
    turns_per_conversation: Quantity | None = None
    days_per_month: QuantityNumber = Decimal(30)

    @field_validator("days_per_month")
    @classmethod
    def _positive_days(cls, value: Decimal) -> Decimal:
        if value <= 0 or value > 31:
            raise ValueError("days_per_month must be greater than 0 and at most 31")
        return value


class ExtraService(StrictModel):
    """An added service priced from a Billing Catalog SKU."""

    catalog_service: str
    sku_id: str | None = None
    quantity: Quantity
    unit: str


class EstimateRequest(StrictModel):
    schema_version: str = "1.0"
    provider: str = "gcp"
    as_of: date | None = None
    region: str | None = None
    currency: str = "USD"
    workload: Workload
    blocks: Blocks = Field(default_factory=Blocks)
    extras: list[ExtraService] = Field(default_factory=list)

    @field_validator("schema_version")
    @classmethod
    def _known_major(cls, value: str) -> str:
        major = value.split(".", 1)[0]
        if not major.isdigit() or int(major) != SUPPORTED_SCHEMA_MAJOR:
            raise ValueError(
                f"unsupported schema_version {value!r}; "
                f"this release reads major version {SUPPORTED_SCHEMA_MAJOR}"
            )
        return value

    @field_validator("currency")
    @classmethod
    def _usd_only(cls, value: str) -> str:
        if value not in SUPPORTED_CURRENCIES:
            raise ValueError(f"currency {value!r} is not supported; only USD is supported")
        return value


MAX_VARIANTS = 6


class Variant(StrictModel):
    """A named partial request deep-merged over the base (dicts merge, lists replace)."""

    name: str = Field(min_length=1, max_length=80)
    overrides: dict[str, Any] = Field(default_factory=dict)


class CompareRequest(StrictModel):
    request: EstimateRequest
    variants: list[Variant] = Field(min_length=1, max_length=MAX_VARIANTS)

    @field_validator("variants")
    @classmethod
    def _unique_names(cls, variants: list[Variant]) -> list[Variant]:
        names = [v.name for v in variants]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates or "base" in names:
            raise ValueError(
                f"variant names must be unique and not 'base' (repeated: {', '.join(duplicates)})"
            )
        return variants


MAX_MODELS = 60


class CompareModelsRequest(StrictModel):
    """One workload priced on several models. Each model name is a model id, an alias or a
    ``<family>:<tier>``. With no list, every family's high, medium and low tier is used."""

    request: EstimateRequest
    models: list[str] | None = Field(default=None, min_length=1, max_length=MAX_MODELS)

    @field_validator("models")
    @classmethod
    def _unique_models(cls, models: list[str] | None) -> list[str] | None:
        if models is None:
            return None
        duplicates = sorted({m for m in models if models.count(m) > 1})
        if duplicates:
            raise ValueError(f"model names must be unique (repeated: {', '.join(duplicates)})")
        return models


class QuickEstimateRequest(StrictModel):
    """A use case in the user's own words, with no volumes: priced at every company size.

    The template is picked from ``use_case`` by the provider's template keywords, so every
    client gets the same answer for the same words. Name ``template`` only when the user did.
    """

    use_case: str = Field(min_length=1, max_length=2000)
    template: TemplateName | None = None
    provider: str = "gcp"
    region: str | None = None
    as_of: date | None = None

    @field_validator("template")
    @classmethod
    def _not_custom(cls, value: str | None) -> str | None:
        if value == "custom":
            raise ValueError("quick_estimate needs a named template, not 'custom'")
        return value
