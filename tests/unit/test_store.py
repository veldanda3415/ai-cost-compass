from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.pricing.store import RateNotFound, load_snapshot

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"
DNS = "gcp.cloud_dns.zone_month"


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


def test_dated_change(store) -> None:
    assert store.get_rate(DNS, date(2026, 6, 30)).price_usd == Decimal(1)
    assert store.get_rate(DNS, date(2026, 7, 1)).price_usd == Decimal(2)
    assert store.get_rate(DNS, date(2027, 1, 1)).price_usd == Decimal(2)


def test_rate_not_found_names_id_and_date(store) -> None:
    with pytest.raises(RateNotFound) as err:
        store.get_rate("gcp.nope", date(2026, 3, 4), context="ai_models/model.input")
    message = str(err.value)
    assert "gcp.nope" in message and "2026-03-04" in message and "ai_models" in message


def test_no_silent_fallback_for_tier_or_endpoint(store) -> None:
    store.get_rate("gcp.model.gemini-2.5-flash.input.priority.global.le_200k", date(2026, 1, 2))
    with pytest.raises(RateNotFound):
        store.get_rate(
            "gcp.model.gemini-2.5-flash.input.priority.us-central1.le_200k", date(2026, 1, 2)
        )


def test_upcoming_changes_within_window(store) -> None:
    assert [r.id for r in store.upcoming_changes([DNS], date(2026, 5, 1))] == [DNS, DNS]
    assert store.upcoming_changes([DNS], date(2026, 1, 1)) == []  # 181 days away
    assert store.upcoming_changes([DNS], date(2026, 7, 1)) == []  # already in effect
    assert store.upcoming_changes([DNS], date(2026, 4, 2), days=90) != []  # 90 days, inclusive


def test_models_and_find_rates(store) -> None:
    models = store.models()
    assert {"gemini-2.5-flash", "claude-sonnet-5-5", "llama-4-maverick"} <= set(models)
    assert models == sorted(models)
    rows = store.find_rates("gcp.model.gemini-2.5-pro.output.*")
    assert rows and all(r.dimension == "output" for r in rows)


def test_catalog_skus(store) -> None:
    skus = store.catalog_skus()
    assert any(s.service == "Pub/Sub" for s in skus)
    assert store.catalog_sku("TEST-PUBSUB-0001").price_usd == Decimal(1)
    assert store.catalog_sku("missing") is None


def test_bundled_snapshot_loads_and_is_cached() -> None:
    bundled = load_snapshot()
    assert bundled is load_snapshot()
    assert bundled.snapshot.rates
    assert bundled.models()
