import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from ai_cost_compass.pricing.catalog import (
    AllowList,
    CatalogClient,
    CatalogError,
    CatalogKeyMissing,
    load_allow_list,
)

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "catalog"
BUILT = date(2026, 12, 17)


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def handler(request: httpx.Request) -> httpx.Response:
    assert request.url.params["key"] == "test-key"
    token = request.url.params.get("pageToken", "")
    path = request.url.path
    if path == "/v1/services":
        return httpx.Response(
            200, json=fixture("services_page2.json" if token else "services_page1.json")
        )
    if path == "/v1/services/TEST-PUBSUB/skus":
        assert request.url.params["currencyCode"] == "USD"
        return httpx.Response(
            200, json=fixture("skus_pubsub_page2.json" if token else "skus_pubsub.json")
        )
    if path == "/v1/services/TEST-STORAGE/skus":
        return httpx.Response(200, json=fixture("skus_storage.json"))
    if path == "/v1/services/TEST-NOTALLOWED/skus":
        raise AssertionError("a service not on the allow-list must not be fetched")
    return httpx.Response(404)


def client(transport_handler=handler, **kwargs) -> CatalogClient:
    return CatalogClient(
        "test-key", transport=httpx.MockTransport(transport_handler), sleep=lambda s: None, **kwargs
    )


ALLOW = AllowList(
    services=["Cloud Pub/Sub", "Cloud Storage", "Cloud SQL"], regions=["us-central1", "global"]
)


def test_paging_and_allow_list() -> None:
    rows, missing = client().fetch(ALLOW, BUILT)
    ids = [r.sku_id for r in rows]
    # Both services pages and both SKU pages were read; the EU-only SKU is filtered out.
    assert ids == ["TEST-SKU-1", "TEST-SKU-2", "TEST-SKU-3"]
    assert missing == ["Cloud SQL"]


def test_sku_mapping_and_tiers() -> None:
    rows, _ = client().fetch(ALLOW, BUILT)
    tiered = next(r for r in rows if r.sku_id == "TEST-SKU-1")
    assert tiered.origin == "catalog"
    assert tiered.unit == "GiB"
    assert tiered.price_usd is None
    assert [(t.start, t.end, t.price_usd) for t in tiered.tiers] == [
        (Decimal(0), Decimal(10), Decimal(0)),
        (Decimal(10), Decimal(100), Decimal("2.5")),
        (Decimal(100), None, Decimal(1)),
    ]
    assert tiered.verified_on == BUILT
    assert tiered.service == "Cloud Pub/Sub"
    assert tiered.description == "Message Delivery Basic"
    assert tiered.regions == ["global"]
    assert tiered.source_url.startswith("https://cloudbilling.googleapis.com/v1/services/")

    flat = next(r for r in rows if r.sku_id == "TEST-SKU-2")
    assert flat.price_usd == Decimal("0.27")
    assert flat.unit == "GiB_month"
    assert flat.tiers is None


def test_missing_key_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GCP_PRICING_API_KEY", raising=False)
    with pytest.raises(CatalogKeyMissing, match="GCP_PRICING_API_KEY is not set"):
        CatalogClient()


def test_retries_on_429_then_succeeds() -> None:
    calls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/services" and calls["n"] < 2:
            calls["n"] += 1
            return httpx.Response(429)
        return handler(request)

    rows, _ = client(flaky).fetch(ALLOW, BUILT)
    assert calls["n"] == 2
    assert rows


def test_gives_up_after_retries() -> None:
    with pytest.raises(CatalogError, match="503"):
        client(lambda r: httpx.Response(503), max_retries=2).list_services()


def test_client_error_is_not_retried() -> None:
    calls = {"n": 0}

    def forbidden(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(403, text="API key not valid")

    with pytest.raises(CatalogError, match="403"):
        client(forbidden).list_services()
    assert calls["n"] == 1


def test_allow_list_file_loads() -> None:
    allow = load_allow_list(ROOT / "rates" / "gcp" / "catalog_services.yaml")
    assert 35 <= len(allow.services) <= 50
    for name in ("Cloud Pub/Sub", "Cloud Storage", "Cloud SQL", "Secret Manager", "Workflows"):
        assert name in allow.services
    assert "us-central1" in allow.regions and "global" in allow.regions
