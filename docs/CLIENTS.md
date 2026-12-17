# MCP client configurations

The ai-cost-compass MCP server can run in two ways:

- **stdio** (`ai-cost-compass-mcp`): the client starts it as a local process. No network is used, and it reads the bundled price snapshot.
- **Stateless streamable HTTP** (`ai-cost-compass-http`, path `/mcp`): run it locally, or deploy it to Cloud Run with `deploy/cloud_run/deploy.sh`.

Both serve the same five tools (`estimate`, `compare`, `list_options`, `search_catalog`, `pricing_sources`) and two kinds of resources (`compass://templates/{name}` and `compass://price-changelog`). The server speaks MCP protocol revision 2026-07-28, which is stateless and has no initialize handshake, and still accepts older clients that use the handshake.

The examples below use `/absolute/path/to/ai-cost-compass` for a local clone that has been set up with `uv sync --all-extras`. After the package is on PyPI, you can replace `uv run --directory <path> ai-cost-compass-mcp` with `uvx --from ai-cost-compass[mcp] ai-cost-compass-mcp`.

## Claude Code

Local (stdio):

```bash
claude mcp add ai-cost-compass -- uv run --directory /absolute/path/to/ai-cost-compass ai-cost-compass-mcp
```

To share it with everyone who works in a project, add `--scope project`. That writes the entry to `.mcp.json`:

```json
{
  "mcpServers": {
    "ai-cost-compass": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/ai-cost-compass", "ai-cost-compass-mcp"]
    }
  }
}
```

Deployed (HTTP, Cloud Run with IAM):

```bash
claude mcp add --transport http ai-cost-compass https://ai-cost-compass-abc123-uc.a.run.app/mcp \
  --header "Authorization: Bearer $(gcloud auth print-identity-token)"
```

Identity tokens expire after about an hour. When yours expires, run the command again. Another option is to run `gcloud run services proxy ai-cost-compass --region us-central1 --port 8080` and add `http://localhost:8080/mcp` with no header.

Check it with `claude mcp list`, then ask: *"Use ai-cost-compass to estimate a support bot for 2,000 users a day on Gemini Flash."*

## Claude Desktop

Edit `claude_desktop_config.json`. On macOS it is in `~/Library/Application Support/Claude/`, and on Windows in `%APPDATA%\Claude\`. Then restart Claude Desktop.

```json
{
  "mcpServers": {
    "ai-cost-compass": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/ai-cost-compass", "ai-cost-compass-mcp"]
    }
  }
}
```

If Claude Desktop cannot find `uv`, give its full path. `which uv` shows it.

For a deployed server, use the local proxy (`gcloud run services proxy ...`) and connect through `mcp-remote` or a custom connector pointed at `http://localhost:8080/mcp`.

## Gemini CLI

Edit `~/.gemini/settings.json` (all projects) or `.gemini/settings.json` (one project).

Local (stdio):

```json
{
  "mcpServers": {
    "ai-cost-compass": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/ai-cost-compass", "ai-cost-compass-mcp"],
      "timeout": 30000
    }
  }
}
```

Deployed (streamable HTTP):

```json
{
  "mcpServers": {
    "ai-cost-compass": {
      "httpUrl": "https://ai-cost-compass-abc123-uc.a.run.app/mcp",
      "headers": {"Authorization": "Bearer <output of gcloud auth print-identity-token>"},
      "timeout": 30000
    }
  }
}
```

Run `/mcp` inside Gemini CLI to check that the five tools are listed.

## Any other MCP client

| Setting | Value |
|---|---|
| stdio command | `uv run --directory /absolute/path/to/ai-cost-compass ai-cost-compass-mcp` (or `python -m ai_cost_compass.server` inside the environment) |
| HTTP URL | `http://localhost:8080/mcp` locally (`uv run ai-cost-compass-http`, port from `$PORT`), or `https://<service>.run.app/mcp` |
| Transport | Streamable HTTP, stateless. Session ids are not used, and JSON responses are returned. |
| Auth | None locally. On Cloud Run, a Google identity token whose audience is the service URL. |

## Plain HTTP (no MCP)

The same HTTP app serves the engine as plain JSON:

```bash
curl -s localhost:8080/healthz
curl -s localhost:8080/options
curl -s "localhost:8080/catalog?q=pub/sub&limit=5"
curl -s -X POST -H 'content-type: application/json' --data @examples/support_chatbot.json localhost:8080/estimate
```

A request that fails validation, or that uses an unknown dropdown value, returns HTTP 422. The response body says what is wrong and lists the allowed values.

## Check that clients agree

Every client calls the same engine, so `estimate` returns the same figures whichever way you reach it. Compare a client's answer with:

```bash
uv run ai-cost-compass estimate examples/support_chatbot.json
```
