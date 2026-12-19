"""``compare_models(request, models)``: one workload priced on several models, ranked by cost.

Each model becomes a compare variant that sets the ``ai_models`` model dropdown, priced by
``compare.estimate_variant`` (the same path as ``compare``). With no model list, the request's
own model comes first, then the high, medium and low tier of every family compared by
default. The result ranks cost only; it never judges answer quality.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ai_cost_compass.engine.assumptions import aligned, common, differing
from ai_cost_compass.engine.compare import estimate_variant
from ai_cost_compass.engine.estimate import Estimation
from ai_cost_compass.engine.price import PricingError
from ai_cost_compass.model_tiers import resolve_model_name, tier_picks
from ai_cost_compass.options import load_options
from ai_cost_compass.pricing.store import RateNotFound, RateStore, load_snapshot
from ai_cost_compass.request import CompareModelsRequest, EstimateRequest, Variant
from ai_cost_compass.resolve import RUNS, ResolveError, resolve, turns_per_month
from ai_cost_compass.result import CompareModelsResult, ModelRow, Range, SkippedModel

ZERO = Decimal(0)
MODEL_BLOCK = "ai_models"
PER_TURN_PLACES = 4
SKIPPABLE = (RateNotFound, ResolveError, PricingError)


def model_variant(name: str) -> Variant:
    return Variant(name=name, overrides={"blocks": {MODEL_BLOCK: {"preset": {"model": name}}}})


def default_models(request: EstimateRequest, store: RateStore) -> list[str]:
    """The request's own main model first, then every family's tiers (families marked
    ``compare_by_default: false`` left out), each model once."""
    provider = request.provider
    families = load_options(provider).model_families
    own = resolve(request).presets[MODEL_BLOCK]["model"]
    names = [own]
    seen = {resolve_model_name(own, store, provider)}
    for pick in tier_picks(store, provider):
        if not families[pick.family].compare_by_default or pick.model in seen:
            continue
        seen.add(pick.model)
        names.append(f"{pick.family}:{pick.tier}")
    return names


def _per_turn(estimation: Estimation) -> Range:
    values = []
    for run in RUNS:
        result = estimation.runs[run]
        turns = turns_per_month(result.values)
        values.append(result.monthly / turns if turns > 0 else ZERO)
    return Range.places(*values, places=PER_TURN_PLACES)


def compare_models(
    request: EstimateRequest,
    models: list[str] | None = None,
    store: RateStore | None = None,
    today: date | None = None,
) -> CompareModelsResult:
    checked = CompareModelsRequest(request=request, models=models)
    store = store or load_snapshot()
    provider = checked.request.provider
    names = checked.models or default_models(checked.request, store)
    options = load_options(provider)
    tiers_of: dict[str, list[str]] = {}
    for pick in tier_picks(store, provider):
        tiers_of.setdefault(pick.model, []).append(f"{pick.family}:{pick.tier}")

    priced: list[tuple[str, str, Estimation]] = []
    skipped: list[SkippedModel] = []
    first_error: Exception | None = None
    for name in names:
        try:
            model_id = resolve_model_name(name, store, provider)
            estimation = estimate_variant(checked.request, model_variant(name), store, today)
        except SKIPPABLE as exc:
            first_error = first_error or exc
            skipped.append(SkippedModel(model=name, reason=str(exc)))
            continue
        priced.append((name, model_id, estimation))
    if not priced:
        assert first_error is not None
        raise first_error

    first = priced[0][2].result.summary.exact_monthly
    assert first is not None
    order = sorted(
        range(len(priced)),
        key=lambda i: (priced[i][2].result.summary.exact_monthly.likely, i),  # type: ignore[union-attr]
    )
    groups = aligned([estimation for _, _, estimation in priced], store)
    shared = common(groups)
    rows = []
    for rank, index in enumerate(order, start=1):
        name, model_id, estimation = priced[index]
        summary = estimation.result.summary
        exact = summary.exact_monthly
        assert exact is not None
        info = options.models.get(model_id)
        rows.append(
            ModelRow(
                model=name,
                model_id=model_id,
                label=info.label if info else model_id,
                family=info.family if info else None,
                tiers=tiers_of.get(model_id, []),
                rank=rank,
                monthly=summary.monthly,
                per_turn=_per_turn(estimation),
                per_conversation=summary.per_conversation,
                delta=Range.cents(
                    exact.low - first.low, exact.likely - first.likely, exact.high - first.high
                ),
                unpriced_lines=summary.unpriced_lines,
                warnings=sorted({w.code for w in estimation.result.warnings}),
                assumptions=differing(groups[index], shared),
            )
        )
    return CompareModelsResult(
        rows=rows,
        skipped=skipped,
        first_model=priced[0][0],
        assumptions=shared,
        snapshot_date=store.snapshot_date,
        as_of=priced[0][2].resolved.as_of,
        scope=priced[0][2].result.summary.scope,
    )
