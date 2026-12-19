"""The cost_architect ADK agent (google-adk 2.17).

It talks to the ai-cost-compass MCP server:

- stdio by default, launching ``ai-cost-compass-mcp`` (or ``python -m ai_cost_compass.server``);
- streamable HTTP when ``COMPASS_MCP_URL`` is set (for Agent Engine calling Cloud Run), with a
  Google identity token for ``COMPASS_MCP_AUDIENCE`` in the Authorization header when that is set.

The model comes from ``COMPASS_AGENT_MODEL``. The agent never computes a figure itself; every
number comes from a tool result.
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Mapping
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import (
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from mcp import StdioServerParameters

from .prompts import INSTRUCTION

DEFAULT_MODEL = "gemini-3.5-flash"
AGENT_NAME = "cost_architect"
TOOLS = [
    "quick_estimate",
    "estimate",
    "compare",
    "compare_models",
    "list_options",
    "search_catalog",
    "pricing_sources",
]
STDIO_TIMEOUT_SECONDS = 30.0
HTTP_TIMEOUT_SECONDS = 30.0


def stdio_params() -> StdioConnectionParams:
    script = shutil.which("ai-cost-compass-mcp")
    if script:
        server = StdioServerParameters(command=script, args=[])
    else:
        server = StdioServerParameters(
            command=sys.executable, args=["-m", "ai_cost_compass.server"]
        )
    return StdioConnectionParams(server_params=server, timeout=STDIO_TIMEOUT_SECONDS)


def identity_token_provider(audience: str) -> Callable[[Any], dict[str, str]]:
    """Headers with a Google ID token for ``audience`` (the Cloud Run service URL)."""

    def headers(_context: Any) -> dict[str, str]:
        import google.auth.transport.requests
        import google.oauth2.id_token

        request = google.auth.transport.requests.Request()
        token = google.oauth2.id_token.fetch_id_token(request, audience)
        return {"Authorization": f"Bearer {token}"}

    return headers


def build_toolset(env: Mapping[str, str] | None = None) -> McpToolset:
    env = os.environ if env is None else env
    url = env.get("COMPASS_MCP_URL", "").strip()
    if not url:
        return McpToolset(connection_params=stdio_params(), tool_filter=TOOLS)
    audience = env.get("COMPASS_MCP_AUDIENCE", "").strip()
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(url=url, timeout=HTTP_TIMEOUT_SECONDS),
        tool_filter=TOOLS,
        header_provider=identity_token_provider(audience) if audience else None,
    )


def build_agent(env: Mapping[str, str] | None = None) -> LlmAgent:
    env = os.environ if env is None else env
    return LlmAgent(
        name=AGENT_NAME,
        model=env.get("COMPASS_AGENT_MODEL", "").strip() or DEFAULT_MODEL,
        description=(
            "Estimates the monthly cost of an AI agent and its data platform on Google Cloud "
            "from a plain-English description, and suggests cheaper variants."
        ),
        instruction=INSTRUCTION,
        tools=[build_toolset(env)],
    )


root_agent = build_agent()
