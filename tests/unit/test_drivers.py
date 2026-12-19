from pathlib import Path

import pytest

from ai_cost_compass.engine.drivers import UNPRICED_NOTE
from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.request import EstimateRequest

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"
SMALL = {"conversations_per_day": 100, "turns_per_conversation": 1, "days_per_month": 10}


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


def request(blocks: dict) -> EstimateRequest:
    return EstimateRequest.model_validate(
        {"as_of": "2026-12-17", "workload": SMALL, "blocks": blocks}
    )


def with_input_spread(pin_all) -> dict:
    blocks = pin_all({})
    for item in blocks["ai_models"]["advanced"]:
        if item["item"] == "model.input_tokens_per_turn":
            item["quantity"] = {"low": 1000, "likely": 3000, "high": 9000}
    return blocks


def test_only_spread_is_reported_first(store, pin_all) -> None:
    result = estimate(request(with_input_spread(pin_all)), store=store)
    assert result.drivers[0].item == "model.input_tokens_per_turn"
    assert result.drivers[0].block == "ai_models"
    assert result.drivers[0].monthly_swing > 0
    # Input tokens also feed Model Armor only when it is on; here it is the only spread.
    assert [d.item for d in result.drivers] == ["model.input_tokens_per_turn"]
    swing = result.summary.monthly.high - result.summary.monthly.low
    assert result.drivers[0].monthly_swing == swing


def test_no_spreads_no_drivers(store, pin_all) -> None:
    result = estimate(request(pin_all({})), store=store)
    assert result.drivers == []


def test_top_three_and_deterministic(store) -> None:
    example = (Path(__file__).parents[2] / "examples" / "support_chatbot.json").read_text()
    first = estimate(EstimateRequest.model_validate_json(example), store=store)
    second = estimate(EstimateRequest.model_validate_json(example), store=store)
    assert len(first.drivers) == 3
    assert first.drivers == second.drivers
    swings = [d.monthly_swing for d in first.drivers]
    assert swings == sorted(swings, reverse=True)
    assert first.biggest_line is not None
    top = max(
        (line for line in first.lines if line.recurrence == "monthly"),
        key=lambda line: line.cost.likely,
    )
    assert first.biggest_line.item == top.item


def test_unpriced_drivers_are_reported_with_note() -> None:
    bundled = load_snapshot().snapshot
    unpriced = bundled.model_copy(
        update={
            "rates": [
                r.model_copy(update={"price_usd": None, "tiers": None}) for r in bundled.rates
            ],
            "catalog": [],
        }
    )
    example = (Path(__file__).parents[2] / "examples" / "support_chatbot.json").read_text()
    result = estimate(EstimateRequest.model_validate_json(example), store=RateStore(unpriced))
    assert result.drivers
    assert all(d.monthly_swing is None and d.note == UNPRICED_NOTE for d in result.drivers)
    assert result.biggest_line is None


def test_wide_range_names_top_driver(store, pin_all) -> None:
    blocks = pin_all({})
    for item in blocks["ai_models"]["advanced"]:
        if item["item"] == "model.input_tokens_per_turn":
            # Wide enough to swamp the template's fixed data-platform cost at this tiny traffic.
            item["quantity"] = {"low": 1000, "likely": 3000, "high": 5_000_000}
    result = estimate(request(blocks), store=store)
    assert result.summary.monthly.high > 3 * result.summary.monthly.low
    [wide] = [w for w in result.warnings if w.code.value == "wide_range"]
    assert wide.items == ["model.input_tokens_per_turn"]
    assert "model.input_tokens_per_turn" in wide.message


def test_no_wide_range_when_spread_is_small(store, pin_all) -> None:
    result = estimate(request(with_input_spread(pin_all)), store=store)
    assert result.summary.monthly.high <= 3 * result.summary.monthly.low
    assert "wide_range" not in {w.code.value for w in result.warnings}


def test_wide_range_rule() -> None:
    from decimal import Decimal

    from ai_cost_compass.engine.estimate import wide_range_warning
    from ai_cost_compass.result import Range

    def summary(low, high):
        class S:
            monthly = Range.cents(Decimal(low), Decimal(low), Decimal(high))

        return S()

    assert wide_range_warning(summary(10, 30), "x") is None
    assert wide_range_warning(summary(10, "30.01"), "x").items == ["x"]
    assert wide_range_warning(summary(0, 0), None) is None
    assert wide_range_warning(summary(0, 5), None).items == []
