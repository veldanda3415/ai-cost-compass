from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.engine.extras import ExtraNotFound, build_lines
from ai_cost_compass.engine.price import price_run
from ai_cost_compass.pricing.models import Snapshot
from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.request import EstimateRequest
from ai_cost_compass.resolve import resolve

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"
AS_OF = date(2026, 12, 17)
PUBSUB = "TEST-PUBSUB-0001"
PICKED = "picked-from-search"


def run(extras: list[dict], store: RateStore | None = None):
    store = store or load_snapshot(FIXTURE)
    resolved = resolve(
        EstimateRequest.model_validate({"as_of": "2026-12-17", "workload": {}, "extras": extras})
    )
    lines, warnings, overrides = build_lines(resolved, resolved.values("likely"), store)
    return price_run(lines, store, AS_OF, overrides), warnings


def test_exact_sku() -> None:
    priced, warnings = run(
        [
            {
                "catalog_service": "Pub/Sub",
                "sku_id": "TEST-PUBSUB-0001",
                "quantity": 200,
                "unit": "GiB",
            }
        ]
    )
    [p] = priced
    assert p.line.rate_id == "gcp.catalog.TEST-PUBSUB-0001"
    assert p.cost == Decimal(200)
    assert p.origin == "catalog"
    assert p.line.block == "extras"
    assert warnings == []


def test_name_only_match_raises_warning() -> None:
    priced, warnings = run([{"catalog_service": "pub sub", "quantity": 10, "unit": "GiB"}])
    [p] = priced
    assert p.line.rate_id == "gcp.catalog.TEST-PUBSUB-0001"  # unit GiB picks delivery, not storage
    [w] = warnings
    assert w.code == "catalog_match_by_name"
    assert "TEST-PUBSUB-0001" in w.message


def test_unknown_sku_id_falls_back_to_name_with_warning() -> None:
    priced, warnings = run(
        [
            {
                "catalog_service": "Pub/Sub",
                "sku_id": "picked-from-search",
                "quantity": 1,
                "unit": "GiB",
            }
        ]
    )
    assert priced[0].line.rate_id == "gcp.catalog.TEST-PUBSUB-0001"
    assert "picked-from-search" in warnings[0].message


def test_unit_picks_the_matching_sku() -> None:
    priced, _ = run([{"catalog_service": "Pub/Sub", "quantity": 5, "unit": "GiB_month"}])
    assert priced[0].line.rate_id == "gcp.catalog.TEST-PUBSUB-0002"


def test_tiered_catalog_sku() -> None:
    priced, _ = run(
        [{"catalog_service": "Cloud Firestore", "quantity": 150000, "unit": "operations"}]
    )
    assert priced[0].cost == Decimal(100000)  # first 50,000 at 0, the rest at 1


def test_no_match_lists_closest_services() -> None:
    with pytest.raises(ExtraNotFound, match="closest services: Cloud SQL"):
        run([{"catalog_service": "Clod SQL", "quantity": 1, "unit": "vcpu_hours"}])


def test_wrong_unit_names_available_units() -> None:
    with pytest.raises(ExtraNotFound, match="GiB_month"):
        run([{"catalog_service": "Pub/Sub", "quantity": 1, "unit": "hours"}])


def test_empty_catalog_gives_unpriced_line() -> None:
    fixture = load_snapshot(FIXTURE).snapshot
    store = RateStore(Snapshot(snapshot_date=fixture.snapshot_date, rates=fixture.rates))
    priced, warnings = run(
        [{"catalog_service": "Pub/Sub", "sku_id": "x", "quantity": 1, "unit": "GiB"}], store
    )
    [p] = priced
    assert p.priced is False and p.cost == 0
    assert warnings == []
