"""Options file and template models (docs/CONTRACT.md section 2) and their loaders."""

from __future__ import annotations

from decimal import Decimal
from functools import cache
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai_cost_compass.request import (
    AdvancedItem,
    BlockInput,
    Quantity,
    QuantityNumber,
    QuantityRange,
)

CostDirection = Literal["up", "down"]
ItemKind = Literal["quantity", "choice", "list"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuantitySetting(_Model):
    """A quantity a preset value sets, with its spread, unit and cost direction."""

    low: QuantityNumber
    likely: QuantityNumber
    high: QuantityNumber
    unit: str
    cost_direction: CostDirection

    def as_range(self) -> QuantityRange:
        return QuantityRange(low=self.low, likely=self.likely, high=self.high)


class PresetValue(_Model):
    label: str
    description: str | None = None
    sets: dict[str, QuantitySetting] = Field(default_factory=dict)


class Dropdown(_Model):
    label: str
    default: str
    values: dict[str, PresetValue] = Field(default_factory=dict)
    # Only for dropdowns whose values come from the snapshot (the ``model`` dropdown).
    values_from: Literal["snapshot"] | None = None
    aliases: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _default_exists(self) -> Dropdown:
        if self.values_from == "snapshot":
            if self.default not in self.aliases and ":" not in self.default:
                raise ValueError(
                    f"default {self.default!r} must be one of the aliases or a <family>:<tier>"
                )
        elif self.default not in self.values:
            raise ValueError(f"default {self.default!r} is not one of the values")
        return self

    def allowed_values(self) -> list[str]:
        if self.values_from == "snapshot":
            return list(self.aliases)
        return list(self.values)


class Bounds(_Model):
    min: QuantityNumber | None = None
    max: QuantityNumber | None = None


class AdvancedItemSpec(_Model):
    id: str
    kind: ItemKind = "quantity"
    unit: str | None = None
    cost_direction: CostDirection | None = None
    description: str
    default: Quantity | None = None
    bounds: Bounds | None = None
    # Choice items: allowed values and the default value.
    values: list[str] | None = None
    default_value: str | None = None
    # Default attributes (for example a role's model) and, for list items, required ones.
    attributes: dict[str, str] = Field(default_factory=dict)
    required_attributes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_kind(self) -> AdvancedItemSpec:
        if self.kind == "choice":
            if not self.values or self.default_value not in self.values:
                raise ValueError(f"choice item {self.id} needs values and a default_value in them")
        else:
            if self.unit is None or self.cost_direction is None:
                raise ValueError(f"quantity item {self.id} needs unit and cost_direction")
        return self


class BlockOptions(_Model):
    label: str
    dropdowns: dict[str, Dropdown]
    advanced: list[AdvancedItemSpec] = Field(default_factory=list)

    def item(self, item_id: str) -> AdvancedItemSpec | None:
        for spec in self.advanced:
            if spec.id == item_id:
                return spec
        return None


class WorkloadField(_Model):
    values: list[Any] = Field(default_factory=list)
    default: Any
    allow_custom: bool = False
    unit: str | None = None
    bounds: Bounds | None = None


class WorkloadOptions(_Model):
    template: WorkloadField
    conversations_per_day: WorkloadField
    turns_per_conversation: WorkloadField
    days_per_month: WorkloadField


class ModelFamily(_Model):
    label: str
    #: False for families that only fit some workloads (speech): compare_models lists them
    #: only when asked for by name.
    compare_by_default: bool = True


class ModelInfo(_Model):
    """What the tier rule needs to know about a model: who makes it, which product line it
    belongs to and its version within that line (newer versions replace older ones)."""

    family: str
    line: str
    version: str
    label: str

    def version_key(self) -> tuple[int, ...]:
        return tuple(int(part) for part in self.version.split("."))


class SizeBlock(_Model):
    """What a company size sets in one block. ``unless`` names dropdown values (as resolved
    from the template and the request) that switch the size's settings off for that block."""

    unless: dict[str, str] = Field(default_factory=dict)
    preset: dict[str, str] = Field(default_factory=dict)
    advanced: list[AdvancedItem] = Field(default_factory=list)


class Size(_Model):
    """A company size (``workload.size``): traffic and data platform set together."""

    label: str
    description: str
    #: one line on the data platform the size assumes, for summaries
    data_summary: str | None = None
    conversations_per_day: Quantity
    blocks: dict[str, SizeBlock] = Field(default_factory=dict)


class QuickVariant(_Model):
    name: str
    overrides: dict[str, Any]


class QuickOptions(_Model):
    """Settings for ``quick_estimate``: a use case in words, priced at every size."""

    default_template: str
    reference_size: str
    provider_label: str
    variants: list[QuickVariant] = Field(default_factory=list)
    not_included: list[str] = Field(default_factory=list)


class Options(_Model):
    version: int
    provider: str
    default_region: str
    constants: dict[str, QuantityNumber] = Field(default_factory=dict)
    workload: WorkloadOptions
    blocks: dict[str, BlockOptions]
    #: old advanced item id -> current id, so saved requests keep resolving
    item_aliases: dict[str, str] = Field(default_factory=dict)
    model_families: dict[str, ModelFamily] = Field(default_factory=dict)
    models: dict[str, ModelInfo] = Field(default_factory=dict)
    sizes: dict[str, Size] = Field(default_factory=dict)
    #: what the provider covers, said under every result
    scope_note: str | None = None
    quick: QuickOptions | None = None

    @model_validator(mode="after")
    def _known_families(self) -> Options:
        for model_id, info in self.models.items():
            if info.family not in self.model_families:
                raise ValueError(f"model {model_id} names unknown family {info.family!r}")
        return self

    @model_validator(mode="after")
    def _known_size_settings(self) -> Options:
        for name, size in self.sizes.items():
            for block_id, setting in size.blocks.items():
                if block_id not in self.blocks:
                    raise ValueError(f"size {name} names unknown block {block_id!r}")
                dropdowns = self.blocks[block_id].dropdowns
                for dropdown_id, value in {**setting.preset, **setting.unless}.items():
                    dropdown = dropdowns.get(dropdown_id)
                    if dropdown is None or (
                        dropdown.values_from is None and value not in dropdown.values
                    ):
                        raise ValueError(
                            f"size {name} sets unknown {block_id}.{dropdown_id} = {value!r}"
                        )
        if self.quick is not None and self.quick.reference_size not in self.sizes:
            raise ValueError(f"quick.reference_size {self.quick.reference_size!r} is not a size")
        return self

    def block(self, block_id: str) -> BlockOptions:
        return self.blocks[block_id]

    def constant(self, name: str) -> Decimal:
        return self.constants[name]


class TemplateWorkload(_Model):
    conversations_per_day: Quantity
    turns_per_conversation: Quantity
    region: str


class Template(_Model):
    name: str
    label: str
    description: str
    #: words that point a plain-English use case at this template (quick_estimate). A word
    #: ending in "*" matches any word starting with it.
    keywords: list[str] = Field(default_factory=list)
    workload: TemplateWorkload
    blocks: dict[str, BlockInput] = Field(default_factory=dict)


@cache
def _read_yaml(provider: str, relative: str) -> Any:
    from ai_cost_compass.providers import get_provider

    resource = get_provider(provider).data_file(relative)
    return yaml.safe_load(resource.read_text(encoding="utf-8"))


@cache
def load_options(provider: str = "gcp") -> Options:
    return Options.model_validate(_read_yaml(provider, "options.yaml"))


@cache
def load_template(provider: str, name: str) -> Template:
    from ai_cost_compass.providers import get_provider

    names = get_provider(provider).template_names()
    if name not in names:
        raise KeyError(f"unknown template {name!r}; templates: {', '.join(names)}")
    return Template.model_validate(_read_yaml(provider, f"templates/{name}.yaml"))


def template_names(provider: str = "gcp") -> list[str]:
    from ai_cost_compass.providers import get_provider

    return get_provider(provider).template_names()
