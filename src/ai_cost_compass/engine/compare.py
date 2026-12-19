"""``compare(request, variants)``: price a base and up to six variants and rank them."""

from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal
from typing import Any

from ai_cost_compass.engine.assumptions import aligned, differing
from ai_cost_compass.engine.estimate import Estimation, estimate_full
from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.request import CompareRequest, EstimateRequest, Variant
from ai_cost_compass.result import (
    ChangedLine,
    CompareResult,
    EstimateResult,
    Range,
    VariantResult,
)

ZERO = Decimal(0)


def deep_merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Dicts merge recursively; lists and scalars replace."""
    out = copy.deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def apply_variant(request: EstimateRequest, variant: Variant) -> EstimateRequest:
    base = request.model_dump(mode="json", exclude_unset=True)
    return EstimateRequest.model_validate(deep_merge(base, variant.overrides))


def estimate_variant(
    request: EstimateRequest, variant: Variant, store: RateStore, today: date | None = None
) -> Estimation:
    """Price one variant: the base request with the variant's overrides merged in. ``compare``
    and ``compare_models`` both price their variants here."""
    return estimate_full(
        apply_variant(request, variant), store=store, today=today, with_drivers=False
    )


def _likely_by_line(result: EstimateResult) -> dict[tuple[str, str, str, str], Decimal]:
    return {
        (line.block, line.item, line.rate_id, line.recurrence): line.cost.likely
        for line in result.lines
    }


def changed_lines(base: EstimateResult, other: EstimateResult) -> list[ChangedLine]:
    before, after = _likely_by_line(base), _likely_by_line(other)
    keys = list(before) + [k for k in after if k not in before]
    out = []
    for key in keys:
        b, a = before.get(key, ZERO), after.get(key, ZERO)
        if b != a:
            out.append(ChangedLine(block=key[0], item=key[1], rate_id=key[2], before=b, after=a))
    return out


def _variant_result(
    name: str, rank: int, result: EstimateResult, base: EstimateResult
) -> VariantResult:
    m, bm = result.summary.monthly, base.summary.monthly
    own = [] if result is base else differing(result.assumptions, base.assumptions)
    return VariantResult(
        assumptions=own,
        name=name,
        rank=rank,
        monthly=m,
        one_time_setup=result.summary.one_time_setup,
        delta=Range.cents(m.low - bm.low, m.likely - bm.likely, m.high - bm.high),
        unpriced_lines=result.summary.unpriced_lines,
        changed_lines=changed_lines(base, result) if result is not base else [],
    )


def compare(
    request: EstimateRequest,
    variants: list[Variant],
    store: RateStore | None = None,
    today: date | None = None,
) -> CompareResult:
    checked = CompareRequest(request=request, variants=variants)  # 1-6 variants, unique names
    store = store or load_snapshot()
    base = estimate_full(checked.request, store=store, today=today, with_drivers=False)
    priced = []
    for index, variant in enumerate(checked.variants):
        estimation = estimate_variant(checked.request, variant, store, today)
        # A variant that turns an input off still lists it, so its change shows.
        [own] = aligned([estimation], store, reference=base.result.assumptions)
        result = estimation.result.model_copy(update={"assumptions": own})
        priced.append((result.summary.exact_monthly.likely, index, variant.name, result))
    priced.sort(key=lambda entry: (entry[0], entry[1]))  # stable: ties keep input order
    return CompareResult(
        base=_variant_result("base", 0, base.result, base.result),
        variants=[
            _variant_result(name, rank, result, base.result)
            for rank, (_, _, name, result) in enumerate(priced, start=1)
        ],
        assumptions=base.result.assumptions,
        snapshot_date=store.snapshot_date,
        as_of=base.resolved.as_of,
        scope=base.result.summary.scope,
    )
