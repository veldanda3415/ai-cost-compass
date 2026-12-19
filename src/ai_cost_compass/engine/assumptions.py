"""Plain-language assumptions: what an estimate rests on (docs/CONTRACT.md section 3).

Order: the workload (template, traffic, region), then the model for each role, the service
tier and the endpoint, then block by block the dropdowns that pick a product and the inputs
that changed a priced line, then the added services.

An input is listed when moving it changes at least one billable line of the likely run: the
block calculators are run again with that one input doubled (or set to 1 when it is 0) and
the lines compared. Inputs left at a zero default are not listed. Every sentence is built
from the input's description and value here, never written by a model.
"""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.estimate import Estimation, build_billable
from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.model_tiers import resolve_model_name
from ai_cost_compass.options import Options, load_options
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.request import BLOCK_IDS
from ai_cost_compass.resolve import (
    CONVERSATIONS_PER_DAY,
    DAYS_PER_MONTH,
    EXTRAS_BLOCK,
    TURNS_PER_CONVERSATION,
    WORKLOAD_BLOCK,
    QuantityLine,
    QuantitySource,
    ResolvedRequest,
)
from ai_cost_compass.result import Assumption, RunValues

ZERO = Decimal(0)
ONE = Decimal(1)
HUNDRED = Decimal(100)
MODEL_BLOCK = "ai_models"
ROLES = ("router", "main", "reasoning")
HEADER_DROPDOWNS = {(MODEL_BLOCK, "model"), (MODEL_BLOCK, "tier")}
HEADER_CHOICES = {"model.endpoint"}
WORKLOAD_LABELS = {
    CONVERSATIONS_PER_DAY: "Conversations per day",
    TURNS_PER_CONVERSATION: "Turns per conversation",
    DAYS_PER_MONTH: "Days per month",
}
UNIT_WORDS = {"token_hours": "token-hours", "million_spans": "million spans", "vcpu": "vCPU"}
SINGULAR = {
    "calls": "call",
    "conversations": "conversation",
    "days": "day",
    "events": "event",
    "hours": "hour",
    "instances": "instance",
    "operations": "operation",
    "queries": "query",
    "refreshes": "refresh",
    "retrievals": "retrieval",
    "rules": "rule",
    "seats": "seat",
    "seconds": "second",
    "tokens": "token",
    "tunnels": "tunnel",
    "turns": "turn",
}
LineSet = frozenset[tuple[str, str, str, str, Decimal]]


# --------------------------------------------------------------------------- formatting


def number(value: Decimal) -> str:
    if value == value.to_integral_value():
        return f"{int(value):,}"
    text = f"{value.normalize():,f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def amount(value: Decimal, unit: str | None, with_unit: bool = True) -> str:
    if unit == "share":
        return f"{number(value * HUNDRED)}%"
    if not unit or not with_unit:
        return number(value)
    words = UNIT_WORDS.get(unit, unit.replace("_", " "))
    if value == 1:
        first, _, rest = words.partition(" ")
        words = " ".join(filter(None, [SINGULAR.get(first, first), rest]))
    return f"{number(value)} {words}"


def source_words(source: QuantitySource, preset: str | None = None) -> str:
    if source == "preset" and preset:
        return f"preset {preset}"
    return {
        "user": "set in the request",
        "template": "template default",
        "preset": "preset",
        "derived": "derived",
    }[source]


def sentence(
    label: str,
    value: RunValues | None,
    unit: str | None,
    source: QuantitySource,
    preset: str | None = None,
    text: str | None = None,
    note: str | None = None,
) -> str:
    notes = []
    if value is not None:
        shown = amount(value.likely, unit)
        if not (value.low == value.likely == value.high):
            low, high = amount(value.low, unit, False), amount(value.high, unit, False)
            notes.append(f"{low} to {high}")
    else:
        shown = text or ""
    if note:
        notes.append(note)
    notes.append(source_words(source, preset))
    return f"{label}: {shown} ({'; '.join(notes)})."


# --------------------------------------------------------------------------- usage test


def _line_set(lines: list[BillableLine]) -> LineSet:
    return frozenset(
        (line.block, line.item, line.rate_id, line.recurrence, line.quantity) for line in lines
    )


def _moved(value: Decimal) -> Decimal:
    return value * 2 if value != 0 else ONE


def _changes_lines(
    resolved: ResolvedRequest, line: QuantityLine, store: RateStore, base: LineSet
) -> bool:
    values = resolved.values("likely")
    moved = {**values, line.item: _moved(values[line.item])}
    return _line_set(build_billable(resolved, moved, store)) != base


def _choice_changes_lines(
    resolved: ResolvedRequest, item: str, allowed: list[str], store: RateStore, base: LineSet
) -> bool:
    values = resolved.values("likely")
    current = resolved.choices[item]
    for other in allowed:
        if other == current:
            continue
        changed = resolved.model_copy(update={"choices": {**resolved.choices, item: other}})
        try:
            lines = build_billable(changed, values, store)
        except Exception:  # noqa: BLE001 - another value that cannot be built still differs
            return True
        if _line_set(lines) != base:
            return True
    return False


# --------------------------------------------------------------------------- sources


def _dropdown_source(resolved: ResolvedRequest, block: str, dropdown: str) -> QuantitySource:
    given = resolved.request.blocks.get(block)
    if given is not None and dropdown in given.preset:
        return "user"
    if resolved.size is not None:
        size = load_options(resolved.provider).sizes[resolved.size].blocks.get(block)
        if (
            size is not None
            and dropdown in size.preset
            and resolved.presets[block].get(dropdown) == size.preset[dropdown]
        ):
            return "preset"
    return "template"


def _choice_source(resolved: ResolvedRequest, options: Options, item: str) -> QuantitySource:
    for block_id in BLOCK_IDS:
        given = resolved.request.blocks.get(block_id)
        for advanced in given.advanced if given else []:
            if options.item_aliases.get(advanced.item, advanced.item) == item:
                return "user"
    return "template"


def _preset_of(options: Options, resolved: ResolvedRequest, block: str, item: str) -> str | None:
    for dropdown_id, dropdown in options.block(block).dropdowns.items():
        chosen = dropdown.values.get(resolved.presets[block][dropdown_id])
        if chosen is not None and item in chosen.sets:
            return f"{dropdown_id} = {resolved.presets[block][dropdown_id]}"
    return None


def _runs(line: QuantityLine) -> RunValues:
    return RunValues(low=line.low, likely=line.likely, high=line.high)


def _quantity(
    options: Options, resolved: ResolvedRequest, line: QuantityLine, label: str
) -> Assumption:
    preset = None
    if line.source == "preset":
        preset = (
            _preset_of(options, resolved, line.block, line.item)
            if line.block in options.blocks
            else None
        )
        if preset is None and resolved.size is not None:
            preset = f"size = {resolved.size}"
    value = _runs(line)
    return Assumption(
        item=line.item,
        block=line.block,
        label=label,
        value=value,
        unit=line.unit,
        source=line.source,
        preset=preset,
        sentence=sentence(label, value, line.unit, line.source, preset),
    )


def _text(
    item: str, block: str, label: str, text: str, source: QuantitySource, note: str | None = None
) -> Assumption:
    return Assumption(
        item=item,
        block=block,
        label=label,
        text=text,
        source=source,
        sentence=sentence(label, None, None, source, text=text, note=note),
    )


# --------------------------------------------------------------------------- build


def _workload(resolved: ResolvedRequest) -> list[Assumption]:
    out = [
        _text(
            "workload.template",
            WORKLOAD_BLOCK,
            "Template",
            resolved.template,
            "user" if "template" in resolved.request.workload.model_fields_set else "template",
        )
    ]
    options = load_options(resolved.provider)
    if resolved.size is not None:
        size = options.sizes[resolved.size]
        out.append(
            _text(
                "workload.size",
                WORKLOAD_BLOCK,
                "Company size",
                f"{resolved.size} ({size.description})",
                "user",
            )
        )
    for item, label in WORKLOAD_LABELS.items():
        line = resolved.line(item)
        assert line is not None
        out.append(_quantity(options, resolved, line, label))
    out.append(
        _text(
            "workload.region",
            WORKLOAD_BLOCK,
            "Region",
            resolved.region,
            "user" if resolved.request.region else "template",
        )
    )
    return out


def _models(resolved: ResolvedRequest, options: Options, store: RateStore) -> list[Assumption]:
    out = []
    preset_model = resolved.presets[MODEL_BLOCK]["model"]
    for role in ROLES:
        share = resolved.line(f"model.role.{role}.share")
        if share is None or max(share.low, share.likely, share.high) <= 0:
            continue
        asked = share.attributes.get("model") or preset_model
        if role == "main" or "model" not in share.attributes:
            source = _dropdown_source(resolved, MODEL_BLOCK, "model")
        else:
            source = share.source
        model_id = resolve_model_name(asked, store, resolved.provider)
        note = None if asked == model_id else f"asked for as {asked}"
        out.append(
            _text(
                f"model.role.{role}.model",
                MODEL_BLOCK,
                f"{role.capitalize()} model",
                model_id,
                source,
                note,
            )
        )
    out.append(
        _text(
            "ai_models.tier",
            MODEL_BLOCK,
            "Service tier",
            resolved.presets[MODEL_BLOCK]["tier"],
            _dropdown_source(resolved, MODEL_BLOCK, "tier"),
        )
    )
    out.append(
        _text(
            "model.endpoint",
            MODEL_BLOCK,
            "Model endpoint",
            resolved.choices["model.endpoint"],
            _choice_source(resolved, options, "model.endpoint"),
        )
    )
    return out


def build_assumptions(
    resolved: ResolvedRequest, store: RateStore, keep: frozenset[str] = frozenset()
) -> list[Assumption]:
    """``keep`` names items to list even when they are 0 in every run: a variant that turns
    something off (caching ``none``) must still say so next to the base that had it on."""
    options = load_options(resolved.provider)
    base_lines = build_billable(resolved, resolved.values("likely"), store)
    base = _line_set(base_lines)
    blocks_with_lines = {line.block for line in base_lines}
    out = _workload(resolved) + _models(resolved, options, store)

    for block_id in BLOCK_IDS:
        kept_here = any(line.item in keep for line in resolved.block_lines(block_id))
        if block_id not in blocks_with_lines and not kept_here:
            continue
        block = options.block(block_id)
        for dropdown_id, dropdown in block.dropdowns.items():
            if (block_id, dropdown_id) in HEADER_DROPDOWNS or dropdown.values_from:
                continue
            value = resolved.presets[block_id][dropdown_id]
            chosen = dropdown.values.get(value)
            if chosen is None or chosen.sets:
                continue  # dropdowns that set quantities show up through those quantities
            out.append(
                _text(
                    f"{block_id}.{dropdown_id}",
                    block_id,
                    dropdown.label,
                    value,
                    _dropdown_source(resolved, block_id, dropdown_id),
                )
            )
        for line in resolved.block_lines(block_id):
            kept = line.item in keep
            if not kept and line.source != "user" and line.low == line.likely == line.high == 0:
                continue  # a zero default prices nothing
            if not kept and not _changes_lines(resolved, line, store, base):
                continue
            spec = block.item(line.item) or block.item(line.item.rsplit(".", 1)[0])
            label = spec.description if spec else line.item
            out.append(_quantity(options, resolved, line, label))
        for spec in block.advanced:
            if spec.kind != "choice" or spec.id in HEADER_CHOICES:
                continue
            if _choice_changes_lines(resolved, spec.id, spec.values or [], store, base):
                out.append(
                    _text(
                        spec.id,
                        block_id,
                        spec.description,
                        resolved.choices[spec.id],
                        _choice_source(resolved, options, spec.id),
                    )
                )

    for line in resolved.block_lines(EXTRAS_BLOCK):
        service = line.attributes.get("catalog_service", "")
        sku = line.attributes.get("sku_id")
        label = f"Added service {service}" + (f" (SKU {sku})" if sku else "")
        out.append(_quantity(options, resolved, line, label))
    return out


def aligned(
    estimations: list[Estimation], store: RateStore, reference: list[Assumption] | None = None
) -> list[list[Assumption]]:
    """Each estimation's assumptions, rebuilt where needed so that every item listed in
    ``reference`` (default: in any of them) is listed in each, even at 0."""
    groups = [e.result.assumptions for e in estimations]
    wanted = {a.item for a in reference} if reference is not None else set()
    if reference is None:
        for group in groups:
            wanted |= {a.item for a in group}
    out = []
    for estimation, group in zip(estimations, groups, strict=True):
        missing = wanted - {a.item for a in group}
        if missing:
            group = build_assumptions(estimation.resolved, store, keep=frozenset(missing))
        out.append(group)
    return out


def differing(assumptions: list[Assumption], shared: list[Assumption]) -> list[Assumption]:
    """The assumptions that are not in ``shared`` with the same value."""
    keys = {_key(a) for a in shared}
    return [a for a in assumptions if _key(a) not in keys]


def common(groups: list[list[Assumption]]) -> list[Assumption]:
    """The assumptions every group has with the same value, in the first group's order."""
    if not groups:
        return []
    others = [{_key(a) for a in group} for group in groups[1:]]
    return [a for a in groups[0] if all(_key(a) in keys for keys in others)]


def _key(a: Assumption) -> tuple[object, ...]:
    value = None if a.value is None else (a.value.low, a.value.likely, a.value.high)
    return (a.item, value, a.text, a.unit)
