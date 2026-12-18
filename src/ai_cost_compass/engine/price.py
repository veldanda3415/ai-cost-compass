"""Pricing core: price one run's billable lines against the snapshot.

Lines are grouped by rate id. Within a group the monthly free tier is used once and the
tiered price is applied to the summed quantity; both are then allocated back to the lines in
proportion to their quantity (docs/COST_MODEL.md section 4).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from ai_cost_compass.pricing.models import PriceTier, RateRecord
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.units import UnitError, convert

ZERO = Decimal(0)
Recurrence = Literal["monthly", "one_time"]
QuantitySource = Literal["template", "preset", "user", "derived"]
Origin = Literal["curated", "catalog", "derived"]


class PricingError(ValueError):
    pass


@dataclass(frozen=True)
class BillableLine:
    block: str
    item: str
    label: str
    rate_id: str
    quantity: Decimal
    unit: str
    recurrence: Recurrence = "monthly"
    quantity_source: QuantitySource = "preset"
    #: None takes the rate row's origin (curated or catalog).
    origin: Origin | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.block, self.item, self.rate_id)


@dataclass(frozen=True)
class PricedLine:
    line: BillableLine
    rate: RateRecord
    quantity_in_rate_unit: Decimal
    free_tier_used: Decimal  # in the line's unit
    cost: Decimal
    priced: bool

    @property
    def origin(self) -> Origin:
        return self.line.origin or self.rate.origin

    @property
    def rate_unit(self) -> str:
        return rate_unit_label(self.rate)

    @property
    def display_rate(self) -> Decimal | None:
        """``price_usd``, or for a tiered rate the first non-zero tier price."""
        if self.rate.price_usd is not None:
            return self.rate.price_usd
        for tier in self.rate.tiers or []:
            if tier.price_usd:
                return tier.price_usd
        return None


def rate_unit_label(rate: RateRecord) -> str:
    size = rate.unit_size
    size_text = f"{int(size):,}" if size == size.to_integral_value() else str(size)
    label = f"per {size_text} {rate.unit}"
    return label + " (tiered)" if rate.tiers else label


def tiered_cost(quantity: Decimal, tiers: list[PriceTier], unit_size: Decimal) -> Decimal:
    """Cost of ``quantity`` (in the rate's unit) across ``tiers``."""
    cost = ZERO
    for tier in sorted(tiers, key=lambda t: t.start):
        upper = quantity if tier.end is None else min(quantity, tier.end)
        portion = upper - tier.start
        if portion > 0:
            cost += portion / unit_size * (tier.price_usd or ZERO)
    return cost


def free_allowance(rate: RateRecord) -> Decimal:
    """The monthly free quantity in the rate's unit (0 while the amount is still null)."""
    free = rate.free_tier
    if free is None or free.quantity is None:
        return ZERO
    return convert(free.quantity, free.unit, rate.unit)


def price_run(
    lines: list[BillableLine],
    store: RateStore,
    as_of: date,
    overrides: dict[str, RateRecord] | None = None,
) -> list[PricedLine]:
    """Price one run. Returns one ``PricedLine`` per input line, in input order.

    ``overrides`` supplies rate rows that are not in the snapshot (an added service whose
    catalog has not been fetched yet); they are looked up before the snapshot.
    """
    overrides = overrides or {}
    # Group by rate id and recurrence: a one-time setup line never shares a monthly allowance.
    groups: dict[tuple[str, str], list[BillableLine]] = {}
    for line in lines:
        groups.setdefault((line.rate_id, line.recurrence), []).append(line)

    priced: dict[int, PricedLine] = {}
    index = {id(line): i for i, line in enumerate(lines)}
    for (rate_id, _recurrence), group in groups.items():
        first = group[0]
        # RateNotFound propagates with the block and item that asked for the rate.
        rate = overrides.get(rate_id) or store.get_rate(
            rate_id, as_of, context=f"{first.block}/{first.item}"
        )
        converted: list[Decimal] = []
        for line in group:
            try:
                converted.append(convert(line.quantity, line.unit, rate.unit))
            except UnitError as exc:
                raise PricingError(
                    f"{line.block}/{line.item}: {exc} (rate {rate_id} is per {rate.unit})"
                ) from exc
        total = sum(converted, ZERO)
        free_used = min(total, free_allowance(rate)) if total > 0 else ZERO
        billable = total - free_used
        if not rate.is_priced:
            group_cost, is_priced = ZERO, False
        elif rate.tiers:
            group_cost, is_priced = tiered_cost(billable, rate.tiers, rate.unit_size), True
        else:
            assert rate.price_usd is not None
            group_cost, is_priced = billable / rate.unit_size * rate.price_usd, True

        for line, quantity in zip(group, converted, strict=True):
            share = quantity / total if total > 0 else ZERO
            free_in_rate_unit = free_used * share
            free_in_line_unit = (
                convert(free_in_rate_unit, rate.unit, line.unit) if free_in_rate_unit else ZERO
            )
            priced[index[id(line)]] = PricedLine(
                line=line,
                rate=rate,
                quantity_in_rate_unit=quantity,
                free_tier_used=free_in_line_unit,
                cost=group_cost * share,
                priced=is_priced,
            )
    return [priced[i] for i in range(len(lines))]
