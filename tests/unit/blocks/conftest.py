"""Helpers for block tests: resolve a request, build one run's lines, price them on the
TEST ONLY fixture snapshot."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.engine.price import price_run
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.providers import get_provider
from ai_cost_compass.request import EstimateRequest
from ai_cost_compass.resolve import resolve

FIXTURE = Path(__file__).parents[2] / "fixtures" / "test_snapshot.json"
AS_OF = date(2026, 12, 17)
# 100 conversations x 1 turn x 10 days = 1,000 turns a month
SMALL = {"conversations_per_day": 100, "turns_per_conversation": 1, "days_per_month": 10}


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


class Run:
    def __init__(self, block: str, store, request: dict, run: str = "likely") -> None:
        body = {"as_of": AS_OF.isoformat(), "workload": SMALL, **request}
        self.resolved = resolve(EstimateRequest.model_validate(body))
        self.values = self.resolved.values(run)
        builder = get_provider("gcp").block_builder(block)
        self.lines = builder(self.resolved, self.values, store)
        self.store = store

    def priced(self):
        return price_run(self.lines, self.store, AS_OF)

    def total(self) -> Decimal:
        return sum((p.cost for p in self.priced()), Decimal(0))

    def by_rate(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for p in self.priced():
            out[p.line.rate_id] = out.get(p.line.rate_id, Decimal(0)) + p.cost
        return out

    def rate_ids(self) -> set[str]:
        return {line.rate_id for line in self.lines}


@pytest.fixture
def run(store):
    def make(block: str, request: dict | None = None, which: str = "likely") -> Run:
        return Run(block, store, request or {}, which)

    return make
