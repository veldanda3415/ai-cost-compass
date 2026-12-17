"""Drivers: the inputs that widen the range most (docs/COST_MODEL.md section 6)."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.estimate import RunResult, price_values
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.resolve import QuantityLine, ResolvedRequest
from ai_cost_compass.result import BiggestLine, CostLine, Driver, to_cents

TOP = 3
SWING_NOTE = "Moving only this input from low to high changes the monthly total by this much"
UNPRICED_NOTE = (
    "unpriced: moving this input changes lines whose rates are not filled in yet, so the swing "
    "is unknown"
)


def _unpriced_quantities(run: RunResult) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for p in run.priced:
        if not p.priced:
            out[p.line.rate_id] = out.get(p.line.rate_id, Decimal(0)) + p.quantity_in_rate_unit
    return out


def swing(resolved: ResolvedRequest, line: QuantityLine, store: RateStore) -> tuple[Decimal, bool]:
    """Monthly swing when only ``line`` moves from its cheap to its costly end, and whether it
    also moves unpriced lines."""
    base = resolved.values("likely")
    costly = price_values(resolved, {**base, line.item: line.costly_end()}, store)
    cheap = price_values(resolved, {**base, line.item: line.cheap_end()}, store)
    moves_unpriced = _unpriced_quantities(costly) != _unpriced_quantities(cheap)
    return costly.monthly - cheap.monthly, moves_unpriced


def find_drivers(resolved: ResolvedRequest, store: RateStore, top: int = TOP) -> list[Driver]:
    known: list[tuple[Decimal, int, QuantityLine]] = []
    unknown: list[tuple[int, QuantityLine]] = []
    for index, line in enumerate(resolved.lines):
        if not line.has_spread:
            continue
        amount, moves_unpriced = swing(resolved, line, store)
        if amount != 0:
            known.append((amount, index, line))
        elif moves_unpriced:
            unknown.append((index, line))
    known.sort(key=lambda entry: (-abs(entry[0]), entry[1]))
    drivers = [
        Driver(item=line.item, block=line.block, monthly_swing=to_cents(amount), note=SWING_NOTE)
        for amount, _, line in known
    ]
    drivers += [
        Driver(item=line.item, block=line.block, monthly_swing=None, note=UNPRICED_NOTE)
        for _, line in unknown
    ]
    return drivers[:top]


def biggest_line(lines: list[CostLine]) -> BiggestLine | None:
    monthly = [line for line in lines if line.recurrence == "monthly" and line.cost.likely > 0]
    if not monthly:
        return None
    top = max(monthly, key=lambda line: line.cost.likely)
    return BiggestLine(item=top.item, block=top.block, label=top.label, likely=top.cost.likely)
