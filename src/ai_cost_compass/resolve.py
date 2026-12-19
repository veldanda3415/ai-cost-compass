"""Resolver: turn an ``EstimateRequest`` into a flat list of tagged quantity lines.

Order of layers, each overriding the one before by item id:

1. template defaults (option-file item defaults and the template's workload numbers),
2. dropdown presets (request preset over company size over template preset over options
   default),
3. advanced items (the template's, the company size's, then the request's),
4. extras.

A company size (``workload.size``) sits between the template and the request: it sets
conversations per day and, block by block, dropdowns and advanced items.

This module is pure: no file writes, no mutated globals. It is provider-agnostic; the
provider's options file and templates supply every id.
"""

from __future__ import annotations

import difflib
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_cost_compass.options import (
    AdvancedItemSpec,
    BlockOptions,
    Bounds,
    Options,
    load_options,
    load_template,
)
from ai_cost_compass.providers import get_provider
from ai_cost_compass.request import (
    BLOCK_IDS,
    AdvancedItem,
    BlockInput,
    EstimateRequest,
    ExtraService,
    QuantityNumber,
    QuantityRange,
)

QuantitySource = Literal["template", "preset", "user", "derived"]
CostDirection = Literal["up", "down"]
Run = Literal["low", "likely", "high"]
RUNS: tuple[Run, ...] = ("low", "likely", "high")

WORKLOAD_BLOCK = "workload"
CONVERSATIONS_PER_DAY = "workload.conversations_per_day"
TURNS_PER_CONVERSATION = "workload.turns_per_conversation"
DAYS_PER_MONTH = "workload.days_per_month"
EXTRAS_BLOCK = "extras"


def extra_item(index: int) -> str:
    return f"extras.{index}"


class ResolveError(ValueError):
    """A request that names something the provider's options do not have."""


class UnknownOption(ResolveError):
    pass


class UnknownItem(ResolveError):
    pass


class QuantityLine(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    block: str
    item: str
    unit: str
    low: QuantityNumber
    likely: QuantityNumber
    high: QuantityNumber
    cost_direction: CostDirection
    source: QuantitySource
    attributes: dict[str, str] = Field(default_factory=dict)

    @property
    def has_spread(self) -> bool:
        return self.low != self.high

    def value(self, run: Run) -> Decimal:
        """The value used in one run: the cheap end, likely, or the costly end."""
        if run == "likely":
            return self.likely
        cheap_is_low = self.cost_direction == "up"
        if run == "low":
            return self.low if cheap_is_low else self.high
        return self.high if cheap_is_low else self.low

    def cheap_end(self) -> Decimal:
        return self.value("low")

    def costly_end(self) -> Decimal:
        return self.value("high")


class PendingWarning(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    items: list[str] = Field(default_factory=list)
    rate_ids: list[str] = Field(default_factory=list)


class WorkloadTotals(BaseModel):
    model_config = ConfigDict(frozen=True)

    conversations_per_month: QuantityRange
    turns_per_month: QuantityRange
    hours_per_month: QuantityRange


class ResolvedRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    request: EstimateRequest
    provider: str
    region: str
    as_of: date
    template: str
    size: str | None = None
    presets: dict[str, dict[str, str]]
    choices: dict[str, str]
    lines: list[QuantityLine]
    extras: list[ExtraService]
    #: block id -> True when every dropdown is at the options default and no advanced item
    #: (from the template or the request) touches the block.
    at_defaults: dict[str, bool]
    workload: WorkloadTotals
    pending_warnings: list[PendingWarning]

    def line(self, item: str) -> QuantityLine | None:
        for line in self.lines:
            if line.item == item:
                return line
        return None

    def block_lines(self, block: str) -> list[QuantityLine]:
        return [line for line in self.lines if line.block == block]

    def values(self, run: Run) -> dict[str, Decimal]:
        """One value per quantity for a run, picked by cost direction."""
        return {line.item: line.value(run) for line in self.lines}

    def echo(self) -> dict[str, Any]:
        blocks: dict[str, Any] = {}
        for block_id in BLOCK_IDS:
            given = self.request.blocks.get(block_id)
            blocks[block_id] = {
                "preset": dict(self.presets[block_id]),
                "advanced": [
                    item.model_dump(mode="json", exclude_none=True)
                    for item in (given.advanced if given else [])
                ],
            }
        workload = {
            "template": self.template,
            **({"size": self.size} if self.size else {}),
            "conversations_per_day": _line_json(self.line(CONVERSATIONS_PER_DAY)),
            "turns_per_conversation": _line_json(self.line(TURNS_PER_CONVERSATION)),
            "days_per_month": _line_json(self.line(DAYS_PER_MONTH))["likely"],
        }
        request = {
            "schema_version": self.request.schema_version,
            "provider": self.provider,
            "as_of": self.as_of.isoformat(),
            "region": self.region,
            "currency": self.request.currency,
            "workload": workload,
            "blocks": blocks,
            "extras": [extra.model_dump(mode="json") for extra in self.extras],
        }
        return {
            "request": request,
            "choices": dict(self.choices),
            "workload_totals": self.workload.model_dump(mode="json"),
            "quantities": [line.model_dump(mode="json") for line in self.lines],
        }


def _line_json(line: QuantityLine | None) -> dict[str, Any]:
    assert line is not None
    return QuantityRange(low=line.low, likely=line.likely, high=line.high).model_dump(mode="json")


# --------------------------------------------------------------------------- helpers


def turns_per_month(values: dict[str, Decimal]) -> Decimal:
    return conversations_per_month(values) * values[TURNS_PER_CONVERSATION]


def conversations_per_month(values: dict[str, Decimal]) -> Decimal:
    return values[CONVERSATIONS_PER_DAY] * values[DAYS_PER_MONTH]


def hours_per_month(values: dict[str, Decimal]) -> Decimal:
    return values[DAYS_PER_MONTH] * 24


def _suggest(word: str, candidates: list[str]) -> list[str]:
    return difflib.get_close_matches(word, candidates, n=3, cutoff=0.5)


def _all_item_ids(options: Options) -> dict[str, str]:
    return {spec.id: block_id for block_id, b in options.blocks.items() for spec in b.advanced}


def _line(
    block: str,
    item: str,
    unit: str,
    rng: QuantityRange,
    direction: CostDirection,
    source: QuantitySource,
    attributes: dict[str, str] | None = None,
) -> QuantityLine:
    return QuantityLine(
        block=block,
        item=item,
        unit=unit,
        low=rng.low,
        likely=rng.likely,
        high=rng.high,
        cost_direction=direction,
        source=source,
        attributes=dict(attributes or {}),
    )


def _bounds_warnings(line: QuantityLine, bounds: Bounds | None) -> list[PendingWarning]:
    if bounds is None:
        return []
    out = []
    if bounds.min is not None and line.low < bounds.min:
        out.append(
            PendingWarning(
                code="quantity_out_of_bounds",
                message=f"{line.item} low {line.low} is below the minimum {bounds.min}",
                items=[line.item],
            )
        )
    if bounds.max is not None and line.high > bounds.max:
        out.append(
            PendingWarning(
                code="quantity_out_of_bounds",
                message=f"{line.item} high {line.high} is above the maximum {bounds.max}",
                items=[line.item],
            )
        )
    return out


# --------------------------------------------------------------------------- resolve


def _resolve_presets(
    block_id: str,
    block: BlockOptions,
    template_preset: dict[str, str],
    request_preset: dict[str, str],
) -> dict[str, str]:
    allowed_ids = list(block.dropdowns)
    for source in (template_preset, request_preset):
        for dropdown_id in source:
            if dropdown_id not in block.dropdowns:
                raise UnknownOption(
                    f"unknown dropdown {dropdown_id!r} in block {block_id!r}; "
                    f"allowed dropdowns: {', '.join(allowed_ids)}"
                )
    resolved: dict[str, str] = {}
    for dropdown_id, dropdown in block.dropdowns.items():
        value = request_preset.get(dropdown_id, template_preset.get(dropdown_id, dropdown.default))
        value = str(value)
        # Snapshot-driven dropdowns (the model list) are checked against the snapshot later.
        if dropdown.values_from is None and value not in dropdown.values:
            raise UnknownOption(
                f"unknown value {value!r} for {block_id}.{dropdown_id}; "
                f"allowed values: {', '.join(dropdown.allowed_values())}"
            )
        resolved[dropdown_id] = value
    return resolved


def _check_item(
    block_id: str, block: BlockOptions, item: AdvancedItem, options: Options
) -> AdvancedItemSpec:
    spec = block.item(item.item)
    if spec is not None:
        return spec
    owners = _all_item_ids(options)
    if item.item in owners:
        raise UnknownItem(
            f"advanced item {item.item!r} belongs to block {owners[item.item]!r}, not {block_id!r}"
        )
    suggestions = _suggest(item.item, [s.id for s in block.advanced]) or _suggest(
        item.item, list(owners)
    )
    hint = f"; did you mean {', '.join(suggestions)}?" if suggestions else ""
    raise UnknownItem(f"unknown advanced item {item.item!r} in block {block_id!r}{hint}")


def _apply_advanced(
    block_id: str,
    block: BlockOptions,
    items: list[AdvancedItem],
    source: QuantitySource,
    options: Options,
    lines: dict[str, QuantityLine],
    choices: dict[str, str],
    specs: dict[str, AdvancedItemSpec],
) -> None:
    for item in items:
        if item.item in options.item_aliases:
            item = item.model_copy(update={"item": options.item_aliases[item.item]})
        spec = _check_item(block_id, block, item, options)
        if item.unit is not None and spec.unit is not None and item.unit != spec.unit:
            from ai_cost_compass.units import UnitError, convert

            try:
                factor = convert(Decimal(1), item.unit, spec.unit)
            except UnitError as exc:
                raise UnknownOption(
                    f"unit {item.unit!r} for {item.item} cannot be converted to {spec.unit!r}"
                ) from exc
            quantity = item.quantity
            if quantity is not None:
                quantity = QuantityRange(
                    low=quantity.low * factor,
                    likely=quantity.likely * factor,
                    high=quantity.high * factor,
                )
            item = item.model_copy(update={"quantity": quantity, "unit": spec.unit})

        if spec.kind == "choice":
            value = (item.attributes or {}).get("value")
            if value is None or value not in (spec.values or []):
                raise UnknownOption(
                    f"choice item {spec.id} needs attributes.value; "
                    f"allowed values: {', '.join(spec.values or [])}"
                )
            choices[spec.id] = value
            continue

        if item.quantity is None:
            raise UnknownOption(f"advanced item {spec.id} needs a quantity")
        assert spec.unit is not None and spec.cost_direction is not None
        attributes = {**spec.attributes, **(item.attributes or {})}
        key = spec.id
        if spec.kind == "list":
            missing = [a for a in spec.required_attributes if a not in attributes]
            if missing:
                raise UnknownOption(f"{spec.id} needs attributes: {', '.join(missing)}")
            key = f"{spec.id}.{attributes.get('name', len(lines))}"
        lines[key] = _line(
            block_id, key, spec.unit, item.quantity, spec.cost_direction, source, attributes
        )
        specs[key] = spec


def resolve(request: EstimateRequest, today: date | None = None) -> ResolvedRequest:
    provider = get_provider(request.provider)
    options = load_options(provider.id)
    template_name = request.workload.template
    template = None if template_name == "custom" else load_template(provider.id, template_name)

    size_name = request.workload.size
    size = None
    if size_name is not None:
        size = options.sizes.get(size_name)
        if size is None:
            raise UnknownOption(
                f"unknown size {size_name!r}; allowed sizes: {', '.join(options.sizes) or 'none'}"
            )

    region = request.region or (template.workload.region if template else options.default_region)
    as_of = request.as_of or today or datetime.now(UTC).date()

    warnings: list[PendingWarning] = []
    all_lines: list[QuantityLine] = []

    # ---- workload
    wl = options.workload
    for item, field_name, spec_field in (
        (CONVERSATIONS_PER_DAY, "conversations_per_day", wl.conversations_per_day),
        (TURNS_PER_CONVERSATION, "turns_per_conversation", wl.turns_per_conversation),
    ):
        given = getattr(request.workload, field_name)
        if given is not None:
            rng, source = given, "user"
        elif size is not None and field_name == "conversations_per_day":
            rng, source = size.conversations_per_day, "preset"
        elif template is not None:
            rng, source = getattr(template.workload, field_name), "template"
        else:
            rng, source = QuantityRange.of(spec_field.default), "template"
        line = _line(WORKLOAD_BLOCK, item, spec_field.unit or "", rng, "up", source)
        all_lines.append(line)
        warnings.extend(_bounds_warnings(line, spec_field.bounds))
    days_source: QuantitySource = (
        "user" if "days_per_month" in request.workload.model_fields_set else "template"
    )
    all_lines.append(
        _line(
            WORKLOAD_BLOCK,
            DAYS_PER_MONTH,
            wl.days_per_month.unit or "days",
            QuantityRange.of(request.workload.days_per_month),
            "up",
            days_source,
        )
    )

    # ---- blocks
    presets: dict[str, dict[str, str]] = {}
    choices: dict[str, str] = {}
    at_defaults: dict[str, bool] = {}
    for block_id in BLOCK_IDS:
        block = options.block(block_id)
        template_input = template.blocks.get(block_id) if template else None
        template_input = template_input or BlockInput()
        request_input = request.blocks.get(block_id) or BlockInput()

        without_size = _resolve_presets(
            block_id, block, template_input.preset, request_input.preset
        )
        size_input = BlockInput()
        size_block = size.blocks.get(block_id) if size is not None else None
        if size_block is not None and not any(
            without_size.get(d) == v for d, v in size_block.unless.items()
        ):
            size_input = BlockInput(preset=size_block.preset, advanced=size_block.advanced)
        resolved_preset = _resolve_presets(
            block_id, block, {**template_input.preset, **size_input.preset}, request_input.preset
        )
        presets[block_id] = resolved_preset
        # "At defaults" means the template and the request left the block alone; a size's
        # settings do not count, so estimated overheads still apply under a size.
        at_defaults[block_id] = (
            all(without_size[d] == dd.default for d, dd in block.dropdowns.items())
            and not template_input.advanced
            and not request_input.advanced
        )

        lines: dict[str, QuantityLine] = {}
        specs: dict[str, AdvancedItemSpec] = {}
        # Layer 1: item defaults from the options file.
        for spec in block.advanced:
            if spec.kind == "choice":
                choices[spec.id] = spec.default_value or ""
            elif spec.kind == "quantity" and spec.default is not None:
                assert spec.unit is not None and spec.cost_direction is not None
                lines[spec.id] = _line(
                    block_id,
                    spec.id,
                    spec.unit,
                    spec.default,
                    spec.cost_direction,
                    "template",
                    spec.attributes,
                )
                specs[spec.id] = spec
        # Layer 2: dropdown presets.
        for dropdown_id, value in resolved_preset.items():
            dropdown = block.dropdowns[dropdown_id]
            preset_value = dropdown.values.get(value)
            if preset_value is None:
                continue
            for item_id, setting in preset_value.sets.items():
                spec = block.item(item_id)
                attributes = spec.attributes if spec else {}
                lines[item_id] = _line(
                    block_id,
                    item_id,
                    setting.unit,
                    setting.as_range(),
                    setting.cost_direction,
                    "preset",
                    attributes,
                )
                if spec is not None:
                    specs[item_id] = spec
        # Layer 3: advanced items, the template's, the size's, then the request's.
        _apply_advanced(
            block_id, block, template_input.advanced, "template", options, lines, choices, specs
        )
        _apply_advanced(
            block_id, block, size_input.advanced, "preset", options, lines, choices, specs
        )
        _apply_advanced(
            block_id, block, request_input.advanced, "user", options, lines, choices, specs
        )

        order = {spec.id: i for i, spec in enumerate(block.advanced)}
        ordered = sorted(
            lines.values(),
            key=lambda ln: (order.get(ln.item, order.get(ln.item.rsplit(".", 1)[0], 10**6)),),
        )
        for line in ordered:
            spec = specs.get(line.item)
            warnings.extend(_bounds_warnings(line, spec.bounds if spec else None))
        all_lines.extend(ordered)

    # ---- extras: one quantity line each, so they take part in the three runs and drivers.
    for index, extra in enumerate(request.extras):
        attributes = {"catalog_service": extra.catalog_service}
        if extra.sku_id:
            attributes["sku_id"] = extra.sku_id
        all_lines.append(
            _line(
                EXTRAS_BLOCK,
                extra_item(index),
                extra.unit,
                extra.quantity,
                "up",
                "user",
                attributes,
            )
        )

    workload = _workload_totals(all_lines)
    return ResolvedRequest(
        request=request,
        provider=provider.id,
        region=region,
        as_of=as_of,
        template=template_name,
        size=size_name,
        presets=presets,
        choices=choices,
        lines=all_lines,
        extras=list(request.extras),
        at_defaults=at_defaults,
        workload=workload,
        pending_warnings=warnings,
    )


def _workload_totals(lines: list[QuantityLine]) -> WorkloadTotals:
    by_item = {line.item: line for line in lines if line.block == WORKLOAD_BLOCK}

    def rng(fn: Any) -> QuantityRange:
        vals = [fn({k: getattr(v, run) for k, v in by_item.items()}) for run in RUNS]
        return QuantityRange(low=vals[0], likely=vals[1], high=vals[2])

    return WorkloadTotals(
        conversations_per_month=rng(conversations_per_month),
        turns_per_month=rng(turns_per_month),
        hours_per_month=rng(hours_per_month),
    )
