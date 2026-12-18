from pathlib import Path

import pytest

from ai_cost_compass.engine.catalog_search import search
from ai_cost_compass.pricing.store import load_snapshot

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


@pytest.mark.parametrize("text", ["pub sub", "Pub/Sub", "PUBSUB", "pubsub message"])
def test_pub_sub_first(store, text: str) -> None:
    result = search(text, store=store)
    assert result.hits[0].sku_id == "TEST-PUBSUB-0001"
    assert result.hits[0].service == "Pub/Sub"


def test_description_match(store) -> None:
    hits = search("read ops", store=store).hits
    assert hits[0].sku_id == "TEST-FIRESTORE-0001"
    assert hits[0].tiered is True


def test_hit_fields(store) -> None:
    hit = search("secret", store=store).hits[0]
    assert hit.model_dump(mode="json") == {
        "sku_id": "TEST-SECRET-0001",
        "service": "Secret Manager",
        "description": "Secret version replica storage",
        "unit": "versions",
        "unit_size": "1",
        "rate": "1",
        "tiered": False,
        "regions": ["global"],
        "source": "https://example.invalid/test-only",
    }


def test_limit_and_no_match(store) -> None:
    assert len(search("pub sub", limit=1, store=store).hits) == 1
    assert search("zzzz", store=store).hits == []


def test_bundled_snapshot_without_catalog_explains_why() -> None:
    result = search("pub sub")
    assert result.catalog_size == 0
    assert "GCP_PRICING_API_KEY" in result.note
