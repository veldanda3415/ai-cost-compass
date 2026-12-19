"""``estimate(request) -> EstimateResult``: three full runs, merged into one result."""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from ai_cost_compass.engine import extras as extras_engine
from ai_cost_compass.engine.price import BillableLine, PricedLine, price_run
from ai_cost_compass.options import load_options
from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.providers import get_provider
from ai_cost_compass.request import BLOCK_IDS, EstimateRequest
from ai_cost_compass.resolve import (
    EXTRAS_BLOCK,
    RUNS,
    PendingWarning,
    ResolvedRequest,
    Run,
    conversations_per_month,
    resolve,
)
from ai_cost_compass.result import (
    BlockTotal,
    CostLine,
    EstimateResult,
    Range,
    RunValues,
    Summary,
    Warning,
    WarningCode,
)

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
WIDE_RANGE_FACTOR = Decimal(3)
EXTRAS_LABEL = "Added services"
LineKey = tuple[str, str, str, str]  # block, item, rate id, recurrence


@dataclass
class RunResult:
    """One priced run of the whole bill."""

    priced: list[PricedLine]
    values: dict[str, Decimal]
    warnings: list[PendingWarning] = field(default_factory=list)

    @property
    def monthly(self) -> Decimal:
        return sum((p.cost for p in self.priced if p.line.recurrence == "monthly"), ZERO)

    @property
    def one_time(self) -> Decimal:
        return sum((p.cost for p in self.priced if p.line.recurrence == "one_time"), ZERO)

    def by_key(self) -> dict[LineKey, PricedLine]:
        return {key_of(p.line): p for p in self.priced}

    def block_total(self, block: str) -> Decimal:
        return sum(
            (
                p.cost
                for p in self.priced
                if p.line.block == block and p.line.recurrence == "monthly"
            ),
            ZERO,
        )


def key_of(line: BillableLine) -> LineKey:
    return (line.block, line.item, line.rate_id, line.recurrence)


def _build(
    resolved: ResolvedRequest, values: dict[str, Decimal], store: RateStore
) -> tuple[list[BillableLine], list[PendingWarning], dict[str, Any]]:
    provider = get_provider(resolved.provider)
    lines: list[BillableLine] = []
    for block in BLOCK_IDS:
        lines.extend(provider.block_builder(block)(resolved, values, store))
    extra_lines, warnings, overrides = extras_engine.build_lines(resolved, values, store)
    lines.extend(extra_lines)
    return lines, warnings, overrides


def build_billable(
    resolved: ResolvedRequest, values: dict[str, Decimal], store: RateStore
) -> list[BillableLine]:
    """The billable lines of one run, before pricing."""
    return _build(resolved, values, store)[0]


def price_values(
    resolved: ResolvedRequest, values: dict[str, Decimal], store: RateStore
) -> RunResult:
    """Run every block calculator and the extras for one set of values, then price them."""
    lines, warnings, overrides = _build(resolved, values, store)
    priced = price_run(lines, store, resolved.as_of, overrides)
    return RunResult(priced=priced, values=values, warnings=warnings)


def price_runs(resolved: ResolvedRequest, store: RateStore) -> dict[Run, RunResult]:
    """Price the whole bill from scratch three times: never scale one run to get another."""
    return {run: price_values(resolved, resolved.values(run), store) for run in RUNS}


def block_warnings(resolved: ResolvedRequest, store: RateStore) -> list[PendingWarning]:
    provider = get_provider(resolved.provider)
    out: list[PendingWarning] = []
    for block in BLOCK_IDS:
        module = importlib.import_module(provider.block_modules[block])
        hook = getattr(module, "pending_warnings", None)
        if hook is not None:
            out.extend(hook(resolved, store))
    return out


def merge_lines(runs: dict[Run, RunResult]) -> list[CostLine]:
    keyed = {run: result.by_key() for run, result in runs.items()}
    order: list[LineKey] = []
    for run in ("likely", "low", "high"):
        for key in keyed[run]:
            if key not in order:
                order.append(key)
    lines = []
    for key in order:
        present = {run: keyed[run].get(key) for run in RUNS}
        sample = next(p for p in (present["likely"], present["low"], present["high"]) if p)

        def pick(run: Run, attr: str, present: dict = present) -> Decimal:
            p = present[run]
            if p is None:
                return ZERO
            return p.line.quantity if attr == "quantity" else getattr(p, attr)

        lines.append(
            CostLine(
                block=sample.line.block,
                item=sample.line.item,
                label=sample.line.label,
                quantity=RunValues(**{run: pick(run, "quantity") for run in RUNS}),
                unit=sample.line.unit,
                rate_id=sample.line.rate_id,
                rate=sample.display_rate,
                rate_unit=sample.rate_unit,
                free_tier_used=RunValues(**{run: pick(run, "free_tier_used") for run in RUNS}),
                cost=Range.cents(*(pick(run, "cost") for run in RUNS)),
                recurrence=sample.line.recurrence,
                quantity_source=sample.line.quantity_source,
                origin=sample.origin,
                source_url=sample.rate.source_url,
                verified_on=sample.rate.verified_on,
                priced=all(p.priced for p in present.values() if p is not None),
            )
        )
    return lines


def block_totals(resolved: ResolvedRequest, runs: dict[Run, RunResult]) -> list[BlockTotal]:
    options = load_options(resolved.provider)
    likely_total = runs["likely"].monthly
    out = []
    for block in (*BLOCK_IDS, EXTRAS_BLOCK):
        label = EXTRAS_LABEL if block == EXTRAS_BLOCK else options.block(block).label
        low, likely, high = (runs[run].block_total(block) for run in RUNS)
        share = float(likely / likely_total) if likely_total > 0 else 0.0
        money = Range.cents(low, likely, high)
        out.append(
            BlockTotal(
                block=block,
                label=label,
                low=money.low,
                likely=money.likely,
                high=money.high,
                share_of_likely=round(share, 4),
            )
        )
    return out


def _to_warning(pending: PendingWarning) -> Warning:
    return Warning(
        code=WarningCode(pending.code),
        message=pending.message,
        rate_ids=list(pending.rate_ids),
        items=list(pending.items),
    )


def collect_warnings(
    resolved: ResolvedRequest,
    runs: dict[Run, RunResult],
    lines: list[CostLine],
    store: RateStore,
) -> list[Warning]:
    pending = list(resolved.pending_warnings) + block_warnings(resolved, store)
    for run in ("likely", "low", "high"):
        pending.extend(runs[run].warnings)
    warnings: list[Warning] = []
    seen: set[tuple[str, str]] = set()
    for item in pending:
        if (item.code, item.message) not in seen:
            seen.add((item.code, item.message))
            warnings.append(_to_warning(item))

    rate_ids = sorted({line.rate_id for line in lines})
    changes = store.upcoming_changes(rate_ids, resolved.as_of)
    if changes:
        dates = sorted(
            {
                f"{row.id} on {d.isoformat()}"
                for row in changes
                for d in (row.effective_from, row.effective_to)
                if d is not None and d > resolved.as_of
            }
        )
        warnings.append(
            Warning(
                code=WarningCode.rate_changes_soon,
                message="Rates used here change within 90 days: " + "; ".join(dates),
                rate_ids=sorted({row.id for row in changes}),
            )
        )

    unpriced = sorted({line.rate_id for line in lines if not line.priced})
    if unpriced:
        count = sum(1 for line in lines if not line.priced)
        warnings.append(
            Warning(
                code=WarningCode.unpriced_rates,
                message=(
                    f"{count} lines use rates that are not filled in yet; they count as zero, so "
                    "the totals are too low until those rates are verified."
                ),
                rate_ids=unpriced,
            )
        )
    return warnings


def wide_range_warning(summary: Summary, top_driver: str | None) -> Warning | None:
    low, high = summary.monthly.low, summary.monthly.high
    if high <= 0 or high <= low * WIDE_RANGE_FACTOR:
        return None
    driver = f" The biggest driver is {top_driver}." if top_driver else ""
    return Warning(
        code=WarningCode.wide_range,
        message=f"The high estimate is more than 3x the low estimate.{driver}",
        items=[top_driver] if top_driver else [],
    )


def summarise(
    resolved: ResolvedRequest, runs: dict[Run, RunResult], lines: list[CostLine], store: RateStore
) -> Summary:
    monthly = [runs[run].monthly for run in RUNS]
    per_conversation = []
    for run in RUNS:
        conversations = conversations_per_month(runs[run].values)
        per_conversation.append(runs[run].monthly / conversations if conversations > 0 else ZERO)
    return Summary(
        monthly=Range.cents(*monthly),
        per_conversation=Range.cents(*per_conversation),
        per_1000_conversations=Range.cents(*(v * THOUSAND for v in per_conversation)),
        one_time_setup=Range.cents(*(runs[run].one_time for run in RUNS)),
        exact_monthly=Range(low=monthly[0], likely=monthly[1], high=monthly[2]),
        snapshot_date=store.snapshot_date,
        as_of=resolved.as_of,
        unpriced_lines=sum(1 for line in lines if not line.priced),
        scope=load_options(resolved.provider).scope_note,
    )


@dataclass
class Estimation:
    """Everything ``estimate`` computed, for reuse by drivers and compare."""

    resolved: ResolvedRequest
    runs: dict[Run, RunResult]
    result: EstimateResult


def estimate_full(
    request: EstimateRequest,
    store: RateStore | None = None,
    today: date | None = None,
    with_drivers: bool = True,
) -> Estimation:
    store = store or load_snapshot()
    resolved = resolve(request, today=today)
    runs = price_runs(resolved, store)
    lines = merge_lines(runs)
    summary = summarise(resolved, runs, lines, store)
    warnings = collect_warnings(resolved, runs, lines, store)

    drivers = []
    biggest = None
    if with_drivers:
        from ai_cost_compass.engine.drivers import biggest_line, find_drivers

        drivers = find_drivers(resolved, store)
        biggest = biggest_line(lines)
    top = drivers[0].item if drivers else None
    wide = wide_range_warning(summary, top)
    if wide is not None:
        warnings.append(wide)

    from ai_cost_compass.engine.assumptions import build_assumptions

    result = EstimateResult(
        summary=summary,
        blocks=block_totals(resolved, runs),
        lines=lines,
        assumptions=build_assumptions(resolved, store),
        drivers=drivers,
        biggest_line=biggest,
        warnings=warnings,
        echo=resolved.echo(),
    )
    return Estimation(resolved=resolved, runs=runs, result=result)


def estimate(
    request: EstimateRequest,
    store: RateStore | None = None,
    today: date | None = None,
) -> EstimateResult:
    """Estimate the monthly cost of a request. Pure: reads only the snapshot."""
    return estimate_full(request, store=store, today=today).result
