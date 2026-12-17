"""Connect to a running ai-cost-compass MCP server over streamable HTTP and get an estimate.

Terminal 1 starts the server on this machine:

    make serve                      # or: uv run ai-cost-compass-http

Terminal 2 runs this client against it:

    uv run python examples/mcp_http_client.py
    uv run python examples/mcp_http_client.py --url http://127.0.0.1:8080/mcp \
        --request examples/support_chatbot.json

It lists the server's tools, estimates the request, compares it with a Flash-Lite variant and
prints where the prices come from. Point --url at any other ai-cost-compass server (for
example one somebody hosts) to use that instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import anyio
from mcp import Client

HERE = Path(__file__).resolve().parent
DEFAULT_URL = "http://127.0.0.1:8080/mcp"


def text_of(result) -> str:
    return "\n".join(part.text for part in result.content if getattr(part, "text", None))


async def run(url: str, request: dict) -> int:
    async with Client(url, read_timeout_seconds=60) as client:
        print(f"Connected to {url} (MCP protocol {client.protocol_version})")
        tools = (await client.list_tools()).tools
        print("Tools:", ", ".join(tool.name for tool in tools))

        estimate = await client.call_tool("estimate", {"request": request})
        if estimate.is_error:
            print(text_of(estimate), file=sys.stderr)
            return 1
        print("\n== estimate ==")
        print(text_of(estimate))
        summary = estimate.structured_content["summary"]
        monthly = summary["monthly"]
        print(
            f"Monthly: low ${monthly['low']}, likely ${monthly['likely']}, high ${monthly['high']}"
        )

        variants = [
            {
                "name": "flash-lite",
                "overrides": {"blocks": {"ai_models": {"preset": {"model": "gemini-flash-lite"}}}},
            }
        ]
        compare = await client.call_tool("compare", {"request": request, "variants": variants})
        print("\n== compare ==")
        print(text_of(compare))

        sources = await client.call_tool("pricing_sources", {})
        print("\n== pricing_sources ==")
        print(text_of(sources))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL, help=f"MCP endpoint (default {DEFAULT_URL})")
    parser.add_argument("--request", type=Path, default=HERE / "support_chatbot.json")
    args = parser.parse_args(argv)
    request = json.loads(args.request.read_text(encoding="utf-8"))
    try:
        return anyio.run(run, args.url, request)
    except Exception as exc:
        cause = connection_error(exc)
        if cause is None:
            raise
        print(f"Could not reach {args.url}: {cause}", file=sys.stderr)
        print("Start the server first in another terminal: make serve", file=sys.stderr)
        return 2


def connection_error(exc: BaseException) -> BaseException | None:
    """The connection failure inside ``exc`` (an exception group from the client), if any."""
    if isinstance(exc, OSError) or type(exc).__name__ == "ConnectError":
        return exc
    for inner in getattr(exc, "exceptions", ()):
        found = connection_error(inner)
        if found is not None:
            return found
    return connection_error(exc.__cause__) if exc.__cause__ else None


if __name__ == "__main__":
    sys.exit(main())
