"""The HTTP app: plain JSON routes and stateless MCP streamable HTTP at /mcp, all in-process."""

import json
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from starlette.testclient import TestClient

from ai_cost_compass.engine.catalog_search import CatalogSearchResult
from ai_cost_compass.engine.compare_models import default_models
from ai_cost_compass.http_app import create_app
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest
from ai_cost_compass.result import CompareModelsResult, CompareResult, EstimateResult
from ai_cost_compass.server import TOOL_ORDER

ROOT = Path(__file__).parents[2]
EXAMPLE = json.loads((ROOT / "examples" / "support_chatbot.json").read_text())
BASE = "http://compass.test"


# ---- plain routes ----------------------------------------------------------------------


def test_healthz() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "snapshot_date": load_snapshot().snapshot_date.isoformat(),
    }


def test_estimate_route() -> None:
    with TestClient(create_app()) as client:
        response = client.post("/estimate", json=EXAMPLE)
    assert response.status_code == 200
    result = EstimateResult.model_validate(response.json())
    assert result.summary.currency == "USD"


def test_estimate_route_bad_dropdown_is_422_with_resolver_message() -> None:
    bad = {"workload": {}, "blocks": {"knowledge": {"preset": {"retrieval": "pinecone"}}}}
    with TestClient(create_app()) as client:
        response = client.post("/estimate", json=bad)
    assert response.status_code == 422
    message = response.json()["error"]
    assert "pinecone" in message and "rag_engine" in message


def test_estimate_route_schema_error_is_422() -> None:
    with TestClient(create_app()) as client:
        response = client.post("/estimate", json={"workload": {}, "currency": "EUR"})
        not_json = client.post("/estimate", content=b"{nope", headers={"content-type": "x"})
    assert response.status_code == 422
    assert "USD" in json.dumps(response.json())
    assert not_json.status_code == 400


def test_compare_route() -> None:
    body = {
        "request": EXAMPLE,
        "variants": [
            {
                "name": "lite",
                "overrides": {"blocks": {"ai_models": {"preset": {"model": "gemini-flash-lite"}}}},
            }
        ],
    }
    with TestClient(create_app()) as client:
        response = client.post("/compare", json=body)
        too_many = client.post(
            "/compare",
            json={"request": EXAMPLE, "variants": [{"name": f"v{i}"} for i in range(7)]},
        )
    assert response.status_code == 200
    assert CompareResult.model_validate(response.json()).variants[0].name == "lite"
    assert too_many.status_code == 422


def test_compare_models_route() -> None:
    example = json.loads((ROOT / "examples" / "compare_models.json").read_text())
    with TestClient(create_app()) as client:
        response = client.post("/compare-models", json=example)
        listed = client.post(
            "/compare-models", json={**example, "models": ["claude-sonnet", "llama"]}
        )
        bad = client.post("/compare-models", json={**example, "models": ["acme:high"]})
    assert response.status_code == 200
    result = CompareModelsResult.model_validate(response.json())
    # No model list: a ranked row for every family and tier in the tier map.
    request = EstimateRequest.model_validate(example["request"])
    expected = set(default_models(request, load_snapshot()))
    assert {row.model for row in result.rows} == expected
    assert [row.rank for row in result.rows] == list(range(1, len(expected) + 1))
    assert result.quality_assessed is False
    assert [row["model"] for row in listed.json()["rows"]] == ["llama", "claude-sonnet"]
    assert bad.status_code == 422 and "acme" in bad.json()["error"]


def test_options_route() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/options")
    assert response.status_code == 200
    body = response.json()
    assert set(body["blocks"]) == {"ai_models", "knowledge", "data", "compute", "network_ops"}
    assert body["templates"]


def test_catalog_route() -> None:
    with TestClient(create_app()) as client:
        ok = client.get("/catalog", params={"q": "pub/sub", "limit": 10})
        bad_limit = client.get("/catalog", params={"q": "x", "limit": "lots"})
        zero = client.get("/catalog", params={"q": "x", "limit": 0})
    assert ok.status_code == 200
    result = CatalogSearchResult.model_validate(ok.json())
    assert result.query == "pub/sub"
    assert bad_limit.status_code == 422
    assert zero.status_code == 422


def test_unknown_route_is_404() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/").status_code == 404


# ---- MCP over stateless streamable HTTP -------------------------------------------------


@asynccontextmanager
async def running(app):
    """Run the app's lifespan (which starts the MCP session manager) around a block."""
    async with app.router.lifespan_context(app):
        yield app


def http_client(app, seen: list[httpx2.Request]) -> httpx2.AsyncClient:
    async def record(request: httpx2.Request) -> None:
        seen.append(request)

    return httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url=BASE,
        event_hooks={"request": [record]},
        timeout=60,
    )


async def call_estimate(app, seen: list[httpx2.Request]) -> dict:
    """One whole MCP client lifetime: a fresh connection that makes a single estimate call."""
    async with http_client(app, seen) as http:
        transport = streamable_http_client(f"{BASE}/mcp", http_client=http)
        async with Client(transport, mode="2026-07-28") as client:
            assert client.protocol_version == "2026-07-28"
            result = await client.call_tool("estimate", {"request": EXAMPLE})
            assert not result.is_error
            return result.structured_content


def test_mcp_two_estimates_without_sessions() -> None:
    seen: list[httpx2.Request] = []

    async def scenario() -> None:
        async with running(create_app()) as app:
            first = await call_estimate(app, seen)
            second = await call_estimate(app, seen)
        assert first == second
        EstimateResult.model_validate(first)

    anyio.run(scenario)
    assert seen, "the client sent no requests"
    methods = [json.loads(r.content).get("method") for r in seen if r.method == "POST"]
    assert "initialize" not in methods
    assert methods.count("tools/call") == 2
    for request in seen:
        assert "mcp-session-id" not in request.headers


def test_mcp_tool_list_over_http() -> None:
    async def scenario() -> None:
        async with running(create_app()) as app, http_client(app, []) as http:
            transport = streamable_http_client(f"{BASE}/mcp", http_client=http)
            async with Client(transport, mode="auto") as client:
                assert client.protocol_version == "2026-07-28"
                tools = (await client.list_tools()).tools
                assert tuple(t.name for t in tools) == TOOL_ORDER
                bad = {"workload": {}, "blocks": {"compute": {"preset": {"runs_on": "toaster"}}}}
                result = await client.call_tool("estimate", {"request": bad})
                assert result.is_error
                assert "toaster" in result.content[0].text

    anyio.run(scenario)


def test_two_app_instances_answer_interleaved_calls_identically() -> None:
    async def scenario() -> None:
        async with running(create_app()) as app_a, running(create_app()) as app_b:
            results = [
                await call_estimate(app_a, []),
                await call_estimate(app_b, []),
                await call_estimate(app_a, []),
                await call_estimate(app_b, []),
            ]
        assert all(r == results[0] for r in results)

        plain = []
        with TestClient(create_app()) as a, TestClient(create_app()) as b:
            for client in (a, b, a, b):
                plain.append(client.post("/estimate", json=EXAMPLE).json())
        assert all(p == plain[0] for p in plain)
        assert plain[0] == results[0]

    anyio.run(scenario)


# ---- quick estimate ----------------------------------------------------------------------

CAR_RENTAL = "estimate the cost for car rental company for automating complete work flow"


def test_quick_estimate_route_matches_engine() -> None:
    from ai_cost_compass.engine.quick import quick_estimate
    from ai_cost_compass.request import QuickEstimateRequest
    from ai_cost_compass.result import QuickEstimateResult

    with TestClient(create_app()) as client:
        response = client.post("/quick-estimate", json={"use_case": CAR_RENTAL})
        bad = client.post("/quick-estimate", json={"use_case": ""})
    assert response.status_code == 200
    result = QuickEstimateResult.model_validate(response.json())
    direct = quick_estimate(QuickEstimateRequest(use_case=CAR_RENTAL))
    assert result.answer_markdown == direct.answer_markdown
    assert result.template == "workflow_operator"
    assert bad.status_code == 422


def test_quick_estimate_tool_text_is_the_server_answer() -> None:
    from ai_cost_compass.engine.quick import quick_estimate
    from ai_cost_compass.request import QuickEstimateRequest

    expected = quick_estimate(QuickEstimateRequest(use_case=CAR_RENTAL)).answer_markdown

    async def scenario() -> None:
        async with running(create_app()) as app, http_client(app, []) as http:
            transport = streamable_http_client(f"{BASE}/mcp", http_client=http)
            async with Client(transport, mode="auto") as client:
                result = await client.call_tool(
                    "quick_estimate", {"request": {"use_case": CAR_RENTAL}}
                )
                assert not result.is_error
                assert result.content[0].text == expected
                assert result.structured_content["answer_markdown"] == expected

    anyio.run(scenario)
