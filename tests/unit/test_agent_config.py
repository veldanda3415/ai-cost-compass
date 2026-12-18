"""The ADK agent's configuration. No model is called."""

import asyncio
import importlib
import sys
from pathlib import Path

import pytest

pytest.importorskip("google.adk")

from google.adk.tools.mcp_tool import (  # noqa: E402
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "agent"))

agent_module = importlib.import_module("cost_architect.agent")
prompts = importlib.import_module("cost_architect.prompts")


def toolset_of(agent) -> McpToolset:
    (toolset,) = agent.tools
    assert isinstance(toolset, McpToolset)
    return toolset


def test_root_agent_imports_with_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("COMPASS_MCP_URL", "COMPASS_MCP_AUDIENCE", "COMPASS_AGENT_MODEL"):
        monkeypatch.delenv(name, raising=False)
    module = importlib.reload(agent_module)
    agent = module.root_agent
    assert agent.name == "cost_architect"
    assert agent.model == module.DEFAULT_MODEL
    assert agent.model.startswith("gemini-") and "flash" in agent.model
    assert agent.instruction == prompts.INSTRUCTION


def test_stdio_by_default() -> None:
    toolset = toolset_of(agent_module.build_agent({}))
    params = toolset._connection_params
    assert isinstance(params, StdioConnectionParams)
    server = params.server_params
    command = " ".join([server.command, *server.args])
    assert "ai-cost-compass-mcp" in command or "ai_cost_compass.server" in command
    assert toolset._header_provider is None


def test_http_when_url_is_set() -> None:
    env = {"COMPASS_MCP_URL": "https://compass-abc.a.run.app/mcp"}
    toolset = toolset_of(agent_module.build_agent(env))
    params = toolset._connection_params
    assert isinstance(params, StreamableHTTPConnectionParams)
    assert params.url == env["COMPASS_MCP_URL"]
    assert toolset._header_provider is None


def test_identity_token_header_when_audience_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    import google.oauth2.id_token

    seen = {}

    def fake_fetch(request, audience):
        seen["audience"] = audience
        return "token-123"

    monkeypatch.setattr(google.oauth2.id_token, "fetch_id_token", fake_fetch)
    env = {
        "COMPASS_MCP_URL": "https://compass-abc.a.run.app/mcp",
        "COMPASS_MCP_AUDIENCE": "https://compass-abc.a.run.app",
    }
    toolset = toolset_of(agent_module.build_agent(env))
    assert toolset._header_provider is not None
    assert toolset._header_provider(None) == {"Authorization": "Bearer token-123"}
    assert seen["audience"] == "https://compass-abc.a.run.app"


def test_model_from_env() -> None:
    agent = agent_module.build_agent({"COMPASS_AGENT_MODEL": "gemini-3.5-pro"})
    assert agent.model == "gemini-3.5-pro"


def test_tool_filter_names_the_six_tools() -> None:
    from ai_cost_compass.server import TOOL_ORDER

    toolset = toolset_of(agent_module.build_agent({}))
    assert sorted(toolset.tool_filter) == sorted(TOOL_ORDER)


def test_instruction_rules() -> None:
    text = prompts.INSTRUCTION
    lower = text.lower()
    assert prompts.NO_ARITHMETIC_RULE in text
    assert "never do arithmetic" in lower
    assert prompts.LIST_PRICE_RULE in text
    assert "list prices as of the snapshot date" in lower
    assert prompts.UNPRICED_RULE in text
    assert "unpriced_lines" in text
    assert lower.index("list_options") < lower.index("call estimate") < lower.index("call compare")
    assert "at most two questions" in lower
    for variant in ("flash-lite", "caching", "cloud run instead of agent engine", "editions"):
        assert variant in lower
    for part in ("low, likely and high", "biggest block", "savings", "assumptions"):
        assert part in lower


def test_env_example_has_names_only() -> None:
    lines = (ROOT / "agent" / "cost_architect" / ".env.example").read_text().splitlines()
    settings = [line for line in lines if line and not line.startswith("#")]
    assert settings
    for line in settings:
        name, _, value = line.partition("=")
        assert name.isupper()
        assert value == "", f"{name} must have no value in .env.example"
    names = {line.partition("=")[0] for line in settings}
    assert {"COMPASS_AGENT_MODEL", "COMPASS_MCP_URL", "COMPASS_MCP_AUDIENCE"} <= names


def test_toolset_lists_the_server_tools_over_stdio() -> None:
    """The real wiring: ADK starts the stdio server and lists its tools (no model call)."""

    async def scenario() -> list[str]:
        toolset = agent_module.build_toolset({})
        try:
            return [tool.name for tool in await toolset.get_tools()]
        finally:
            await toolset.close()

    names = asyncio.run(scenario())
    assert sorted(names) == sorted(agent_module.TOOLS)


def test_root_env_example_has_names_only() -> None:
    lines = (ROOT / ".env.example").read_text().splitlines()
    settings = [line for line in lines if line and not line.startswith("#")]
    assert [line.partition("=") for line in settings] == [("GCP_PRICING_API_KEY", "=", "")]


def test_prompt_lists_every_template() -> None:
    from ai_cost_compass.options import template_names

    assert sorted(prompts.TEMPLATES) == template_names("gcp")
    for name in prompts.TEMPLATES:
        assert f"- {name}: " in prompts.INSTRUCTION
