"""Helpers shared by the Google Cloud block calculators."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine, Origin, QuantitySource, Recurrence
from ai_cost_compass.providers import rate_id
from ai_cost_compass.resolve import ResolvedRequest

ZERO = Decimal(0)


def q(values: dict[str, Decimal], item: str) -> Decimal:
    """The run's value for an item, or 0 when the item was not resolved."""
    return values.get(item, ZERO)


class LineBuilder:
    """Collects billable lines for one block, merging lines with the same key."""

    def __init__(self, resolved: ResolvedRequest, block: str) -> None:
        self.resolved = resolved
        self.block = block
        self._lines: dict[tuple[str, str, str], BillableLine] = {}

    def rate(self, billable: str, **params: str) -> str:
        params.setdefault("region", self.resolved.region)
        return rate_id(self.resolved.provider, self.block, billable, **params)

    def source(self, item: str) -> QuantitySource:
        line = self.resolved.line(item)
        return line.source if line is not None else "template"

    def add(
        self,
        item: str,
        label: str,
        billable: str,
        quantity: Decimal,
        unit: str,
        *,
        source_item: str | None = None,
        source: QuantitySource | None = None,
        recurrence: Recurrence = "monthly",
        origin: Origin | None = None,
        **params: str,
    ) -> None:
        if quantity <= 0:
            return
        rid = self.rate(billable, **params)
        key = (item, rid, recurrence)
        existing = self._lines.get(key)
        if existing is not None:
            self._lines[key] = BillableLine(
                existing.block,
                existing.item,
                existing.label,
                rid,
                existing.quantity + quantity,
                unit,
                recurrence,
                existing.quantity_source,
                existing.origin,
            )
            return
        quantity_source = source or self.source(source_item or item)
        self._lines[key] = BillableLine(
            self.block, item, label, rid, quantity, unit, recurrence, quantity_source, origin
        )

    def lines(self) -> list[BillableLine]:
        return list(self._lines.values())
