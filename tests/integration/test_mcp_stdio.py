"""The MCP server over stdio, driven by the SDK client in a real subprocess."""

import json
import sys
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

from ai_cost_compass.engine.catalog_search import CatalogSearchResult
from ai_cost_compass.engine.sources import PricingSources
from ai_cost_compass.result import CompareResult, EstimateResult
from ai_cost_compass.server import TOOL_ORDER

ROOT = Path(__file__).parents[2]
EXAMPLE = json.loads((ROOT / "examples" / "support_chatbot.json").read_text())
SERVER = StdioServerParameters(command=sys.executable, args=["-m", "ai_cost_compass.server"])


def run(coro_fn):
    return anyio.run(coro_fn)


@pytest.mark.parametrize("mode", ["auto", "2026-07-28"])
def test_stdio_tools(mode: str) -> None:
    async def scenario() -> None:
        async with Client(SERVER, mode=mode, read_timeout_seconds=60) as client:
            # auto probes server/discover; the pinned mode skips any initialize handshake
            assert client.protocol_version == "2026-07-28"

            tools = (await client.list_tools()).tools
            assert tuple(t.name for t in tools) == TOOL_ORDER
            for tool in tools:
                assert "list prices" in tool.description.lower()
            estimate_tool = tools[0]
            assert "request" in estimate_tool.input_schema["properties"]

            result = await client.call_tool("estimate", {"request": EXAMPLE})
            assert not result.is_error
            parsed = EstimateResult.model_validate(result.structured_content)
            assert parsed.summary.monthly.likely > 0
            assert "Unpriced lines: 0" in result.content[0].text

            variants = [
                {
                    "name": "lite",
                    "overrides": {
                        "blocks": {"ai_models": {"preset": {"model": "gemini-flash-lite"}}}
                    },
                },
                {
                    "name": "cloud_run",
                    "overrides": {"blocks": {"compute": {"preset": {"runs_on": "cloud_run"}}}},
                },
            ]
            result = await client.call_tool("compare", {"request": EXAMPLE, "variants": variants})
            assert not result.is_error
            compared = CompareResult.model_validate(result.structured_content)
            assert {v.name for v in compared.variants} == {"lite", "cloud_run"}

            result = await client.call_tool("list_options", {})
            assert not result.is_error
            options = result.structured_content
            assert set(options["blocks"]) == {
                "ai_models",
                "knowledge",
                "data",
                "compute",
                "network_ops",
            }
            assert options["models"]

            result = await client.call_tool("search_catalog", {"text": "pub sub", "limit": 5})
            assert not result.is_error
            CatalogSearchResult.model_validate(result.structured_content)

            result = await client.call_tool("pricing_sources", {})
            assert not result.is_error
            assert PricingSources.model_validate(result.structured_content).rate_count > 0

    run(scenario)


def test_bad_dropdown_value_is_a_tool_error() -> None:
    async def scenario() -> None:
        async with Client(SERVER, mode="2026-07-28", read_timeout_seconds=60) as client:
            bad = {"workload": {}, "blocks": {"knowledge": {"preset": {"retrieval": "pinecone"}}}}
            result = await client.call_tool("estimate", {"request": bad})
            assert result.is_error
            text = result.content[0].text
            assert "pinecone" in text and "rag_engine" in text and "vector_search" in text
            assert "Traceback" not in text

            result = await client.call_tool(
                "estimate", {"request": {"workload": {}, "currency": "EUR"}}
            )
            assert result.is_error and "USD" in result.content[0].text

    run(scenario)


def test_resources() -> None:
    async def scenario() -> None:
        async with Client(SERVER, mode="2026-07-28", read_timeout_seconds=60) as client:
            uris = {str(r.uri) for r in (await client.list_resources()).resources}
            assert "compass://templates/support_chatbot" in uris
            assert "compass://price-changelog" in uris
            template = await client.read_resource("compass://templates/support_chatbot")
            assert json.loads(template.contents[0].text)["name"] == "support_chatbot"
            changelog = await client.read_resource("compass://price-changelog")
            assert "Price changelog" in changelog.contents[0].text

    run(scenario)
