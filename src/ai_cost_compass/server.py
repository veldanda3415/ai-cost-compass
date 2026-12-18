"""MCP server: the six tools over stdio (``ai-cost-compass-mcp``).

Built on the MCP Python SDK's ``MCPServer`` (mcp 2.3), which serves protocol revision
2026-07-28 (stateless: no protocol sessions, no initialize handshake, ``server/discover``)
and still answers handshake-era clients. The same server is mounted over stateless
streamable HTTP by ``http_app.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent
from pydantic import ValidationError

from ai_cost_compass import __version__
from ai_cost_compass.engine.catalog_search import CatalogSearchResult, search
from ai_cost_compass.engine.compare import compare as compare_engine
from ai_cost_compass.engine.compare_models import compare_models as compare_models_engine
from ai_cost_compass.engine.estimate import estimate as estimate_engine
from ai_cost_compass.engine.listing import list_options as list_options_engine
from ai_cost_compass.engine.price import PricingError
from ai_cost_compass.engine.sources import PricingSources
from ai_cost_compass.engine.sources import pricing_sources as pricing_sources_engine
from ai_cost_compass.options import load_template, template_names
from ai_cost_compass.pricing.store import RateNotFound
from ai_cost_compass.providers import UnknownProvider
from ai_cost_compass.request import EstimateRequest, Variant
from ai_cost_compass.resolve import ResolveError
from ai_cost_compass.result import CompareModelsResult, CompareResult, EstimateResult

NAME = "ai-cost-compass"
TOOL_ORDER = (
    "estimate",
    "compare",
    "compare_models",
    "list_options",
    "search_catalog",
    "pricing_sources",
)
USER_ERRORS = (ResolveError, ValidationError, RateNotFound, PricingError, UnknownProvider)

LIST_PRICES = (
    "Figures are list prices as of the snapshot date, with no negotiated discounts, committed "
    "use or credits. Every number comes from this tool: do not do arithmetic on top of it."
)
INSTRUCTIONS = (
    "ai-cost-compass estimates what an AI agent and its data platform cost per month on Google "
    "Cloud, as a low, likely and high range over five blocks. Call list_options first to see "
    "templates, dropdowns and models; build an EstimateRequest; call estimate; use compare for "
    "cheaper variants and compare_models to price the same workload on several models. "
    + LIST_PRICES
)


def _money(value: Decimal) -> str:
    return f"${value:,.2f}"


def estimate_summary(result: EstimateResult) -> str:
    s = result.summary
    biggest = max(result.blocks, key=lambda b: b.likely)
    biggest_text = (
        f"Biggest block: {biggest.label} ({_money(biggest.likely)} likely). "
        if biggest.likely > 0
        else "No block has a priced cost yet. "
    )
    text = (
        f"Monthly {s.currency}: low {_money(s.monthly.low)}, likely {_money(s.monthly.likely)}, "
        f"high {_money(s.monthly.high)} (list prices as of snapshot {s.snapshot_date}). "
        f"{biggest_text}Unpriced lines: {s.unpriced_lines}."
    )
    if s.unpriced_lines:
        text += " Some rates are not filled in yet, so the totals are too low."
    return text


def compare_summary(result: CompareResult) -> str:
    best = result.variants[0]
    return (
        f"Base likely {_money(result.base.monthly.likely)} per month. Cheapest variant: "
        f"{best.name} at {_money(best.monthly.likely)} (delta {_money(best.delta.likely)}). "
        f"List prices as of snapshot {result.snapshot_date}."
    )


def compare_models_summary(result: CompareModelsResult) -> str:
    cheapest, dearest = result.rows[0], result.rows[-1]
    text = (
        f"{len(result.rows)} models priced. Cheapest: {cheapest.label} at "
        f"{_money(cheapest.monthly.likely)} likely per month; most expensive: {dearest.label} at "
        f"{_money(dearest.monthly.likely)}. List prices as of snapshot {result.snapshot_date}. "
        + result.quality_note
    )
    if result.skipped:
        text += f" Skipped {len(result.skipped)} models that cannot be priced for this request."
    return text


def _changelog_text() -> str:
    packaged = files("ai_cost_compass").joinpath("data", "PRICE_CHANGELOG.md")
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    repo = Path(__file__).resolve().parents[2] / "rates" / "PRICE_CHANGELOG.md"
    if repo.is_file():
        return repo.read_text(encoding="utf-8")
    return "# Price changelog\n\nNot bundled with this installation.\n"


def _template_reader(name: str) -> Callable[[], str]:
    def read_template() -> str:
        return load_template("gcp", name).model_dump_json(indent=2)

    return read_template


def build_server() -> MCPServer:
    server = MCPServer(
        NAME,
        title="AI Cost Compass",
        description="Monthly cost estimates for AI agents and their data platform",
        instructions=INSTRUCTIONS,
        version=__version__,
        website_url="https://github.com/veldanda3415/ai-cost-compass",
    )

    @server.tool(
        name="estimate",
        title="Estimate monthly cost",
        description=(
            "Estimate the monthly cost of an AI agent workload as a low, likely and high range, "
            "broken into AI models, knowledge and RAG, data and analytics, compute and runtime, "
            "networking and operations, and added services, with every line traced to a rate. "
            + LIST_PRICES
        ),
    )
    def estimate(request: EstimateRequest) -> Annotated[CallToolResult, EstimateResult]:
        try:
            result = estimate_engine(request)
        except USER_ERRORS as exc:
            raise ToolError(str(exc)) from exc
        return CallToolResult(
            content=[TextContent(type="text", text=estimate_summary(result))],
            structured_content=result.model_dump(mode="json"),
        )

    @server.tool(
        name="compare",
        title="Compare variants",
        description=(
            "Price a base request and 1 to 6 named variants (partial requests deep-merged over "
            "the base: dicts merge, lists replace) and rank them by likely monthly total, with "
            "deltas against the base and the lines that changed. " + LIST_PRICES
        ),
    )
    def compare(
        request: EstimateRequest, variants: list[Variant]
    ) -> Annotated[CallToolResult, CompareResult]:
        try:
            result = compare_engine(request, variants)
        except USER_ERRORS as exc:
            raise ToolError(str(exc)) from exc
        return CallToolResult(
            content=[TextContent(type="text", text=compare_summary(result))],
            structured_content=result.model_dump(mode="json"),
        )

    @server.tool(
        name="compare_models",
        title="Compare models",
        description=(
            "Price one workload on several models and rank them by likely monthly total, with "
            "cost per turn and per conversation and the change against the first model. Models "
            "are model ids, aliases or <family>:<tier> (high, medium, low); with no list, every "
            "family's high, medium and low tier. Ranks cost only, never quality. " + LIST_PRICES
        ),
    )
    def compare_models(
        request: EstimateRequest, models: list[str] | None = None
    ) -> Annotated[CallToolResult, CompareModelsResult]:
        try:
            result = compare_models_engine(request, models)
        except USER_ERRORS as exc:
            raise ToolError(str(exc)) from exc
        return CallToolResult(
            content=[TextContent(type="text", text=compare_models_summary(result))],
            structured_content=result.model_dump(mode="json"),
        )

    @server.tool(
        name="list_options",
        title="List options",
        description=(
            "The workload row, the five blocks with their dropdowns, allowed values, defaults "
            "and advanced items, the templates, and the models priced in the snapshot. Call this "
            "first to build an EstimateRequest. " + LIST_PRICES
        ),
    )
    def list_options() -> dict[str, Any]:
        return list_options_engine()

    @server.tool(
        name="search_catalog",
        title="Search the Billing Catalog",
        description=(
            "Find Cloud Billing Catalog SKUs in the snapshot by service name or description, "
            "to add a service under extras. Returns sku_id, service, description, unit, rate "
            "and source. " + LIST_PRICES
        ),
    )
    def search_catalog(text: str, limit: int = 10) -> CatalogSearchResult:
        return search(text, limit=limit)

    @server.tool(
        name="pricing_sources",
        title="Pricing sources",
        description=(
            "Snapshot date, rate counts by family and origin, unpriced count, the pricing pages "
            "the rates come from, and known gaps. " + LIST_PRICES
        ),
    )
    def pricing_sources() -> PricingSources:
        return pricing_sources_engine()

    for template in template_names("gcp"):
        server.resource(
            f"compass://templates/{template}",
            name=f"template-{template}",
            title=load_template("gcp", template).label,
            description=load_template("gcp", template).description,
            mime_type="application/json",
        )(_template_reader(template))

    @server.resource(
        "compass://price-changelog",
        name="price-changelog",
        title="Price changelog",
        description="Dated changes to the price snapshot",
        mime_type="text/markdown",
    )
    def price_changelog() -> str:
        return _changelog_text()

    return server


def main() -> None:
    build_server().run("stdio")


if __name__ == "__main__":
    main()
