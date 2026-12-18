from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.engine.price import BillableLine, PricingError, price_run, tiered_cost
from ai_cost_compass.pricing.models import PriceTier, RateRecord, Snapshot
from ai_cost_compass.pricing.store import RateNotFound, RateStore, load_snapshot

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"
AS_OF = date(2026, 12, 17)
LOGGING = "gcp.cloud_logging.ingest"  # fixture: 1 per GiB, 50 GiB free
EGRESS = "gcp.network.us-central1.egress.internet"  # fixture: tiers 0-10 @10, 10-100 @5, 100+ @1


@pytest.fixture
def store() -> RateStore:
    return load_snapshot(FIXTURE)


def line(qty, rate_id=LOGGING, unit="GiB", item="ops.logging") -> BillableLine:
    return BillableLine("network_ops", item, "Logging", rate_id, Decimal(qty), unit)


def test_below_free_tier_costs_zero(store) -> None:
    [p] = price_run([line(40)], store, AS_OF)
    assert p.cost == 0
    assert p.free_tier_used == 40
    assert p.priced


def test_just_above_free_tier_costs_only_excess(store) -> None:
    [p] = price_run([line("50.5")], store, AS_OF)
    assert p.cost == Decimal("0.5")
    assert p.free_tier_used == 50


def test_free_tier_used_once_across_lines_and_split_in_proportion(store) -> None:
    a, b = price_run([line(30, item="a"), line(90, item="b")], store, AS_OF)
    # 120 GiB total, 50 free, 70 billable at 1 per GiB
    assert a.cost + b.cost == Decimal(70)
    assert a.free_tier_used == Decimal("12.5") and b.free_tier_used == Decimal("37.5")
    assert a.cost == Decimal("17.5") and b.cost == Decimal("52.5")


def test_three_tier_rate(store) -> None:
    [p] = price_run([line(150, rate_id=EGRESS, item="egress")], store, AS_OF)
    # 10 x 10 + 90 x 5 + 50 x 1
    assert p.cost == Decimal(600)
    assert p.display_rate == Decimal(10)
    assert p.rate_unit == "per 1 GiB (tiered)"


def test_tiered_cost_function() -> None:
    tiers = [
        PriceTier.model_validate({"from": 0, "to": 10, "price_usd": 0}),
        PriceTier.model_validate({"from": 10, "to": None, "price_usd": 2}),
    ]
    assert tiered_cost(Decimal(5), tiers, Decimal(1)) == 0
    assert tiered_cost(Decimal(15), tiers, Decimal(1)) == 10
    assert tiered_cost(Decimal(15), tiers, Decimal(10)) == 1


def test_null_rate_costs_zero_and_is_unpriced() -> None:
    row = RateRecord(id="gcp.x", family="data", product="X", dimension="d", unit="GiB")
    store = RateStore(Snapshot(snapshot_date=AS_OF, rates=[row]))
    [p] = price_run([line(5, rate_id="gcp.x")], store, AS_OF)
    assert p.cost == 0
    assert p.priced is False


def test_units_are_converted_to_the_rate_unit(store) -> None:
    # 100 GB = 93.13... GiB; below the 50 GiB? no: above. Free 50 GiB, rest billable.
    [p] = price_run([line(100, unit="GB")], store, AS_OF)
    gib = Decimal(100) * Decimal(10**9) / Decimal(2**30)
    assert p.quantity_in_rate_unit == gib
    assert p.cost == gib - 50
    # free tier used is reported back in the line's unit (GB)
    assert p.free_tier_used == Decimal(50) * Decimal(2**30) / Decimal(10**9)


def test_unit_mismatch_is_an_error(store) -> None:
    with pytest.raises(PricingError, match="network_ops/ops.logging"):
        price_run([line(1, unit="hours")], store, AS_OF)


def test_rate_not_found_has_context(store) -> None:
    with pytest.raises(RateNotFound, match="needed by network_ops/ops.logging"):
        price_run([line(1, rate_id="gcp.missing")], store, AS_OF)


def test_everything_is_decimal(store) -> None:
    for p in price_run([line(70), line(150, rate_id=EGRESS, item="e")], store, AS_OF):
        assert isinstance(p.cost, Decimal)
        assert isinstance(p.free_tier_used, Decimal)
        assert isinstance(p.quantity_in_rate_unit, Decimal)


def test_output_order_matches_input(store) -> None:
    lines = [line(1, item="a"), line(1, rate_id=EGRESS, item="b"), line(2, item="c")]
    assert [p.line.item for p in price_run(lines, store, AS_OF)] == ["a", "b", "c"]
