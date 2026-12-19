# MCP client configurations

The ai-cost-compass MCP server can run in two ways:

- **stdio** (`ai-cost-compass-mcp`): the client starts it as a local process. No network is used, and it reads the bundled price snapshot.
- **Stateless streamable HTTP** (`ai-cost-compass-http` or `make serve`, path `/mcp`): run it on your machine in one terminal and connect from another (below). If you choose to host your own copy, `deploy/cloud_run/deploy.sh` puts it on Cloud Run; nothing is hosted for you.

Both serve the same seven tools (`quick_estimate`, `estimate`, `compare`, `compare_models`, `list_options`, `search_catalog`, `pricing_sources`) and two kinds of resources (`compass://templates/{name}` and `compass://price-changelog`). The server speaks MCP protocol revision 2026-07-28, which is stateless and has no initialize handshake, and still accepts older clients that use the handshake.

## Already set up in the repo

A clone already carries project-level MCP configs, so these tools connect once you open the folder. You need [uv](https://docs.astral.sh/uv/); nothing else to install, because `uv run --extra mcp` sets up the environment on first start (no server to start by hand).

| Client | File | What to do |
|---|---|---|
| Claude Code | `.mcp.json` | Run `claude` in the repo and approve `ai-cost-compass` when asked (or `/mcp`). |
| VS Code (GitHub Copilot) | `.vscode/mcp.json` | Click **Start** above the server in the file, then use Copilot Chat in **Agent** mode. Copilot needs a plan (Free works); without one it shows the server as stopped, "blocked by the managed policy". |
| Cursor | `.cursor/mcp.json` | Enable `ai-cost-compass` in Settings → MCP when Cursor offers it. |
| Kiro | `.kiro/settings/mcp.json` | Open the folder; the server appears in the Kiro panel's MCP Servers list. |
| Gemini CLI | `.gemini/settings.json` | Run `gemini` in the repo; `/mcp` lists the server. |

Claude Desktop and other clients that only have a global config still need the snippets below.

The examples below use `/absolute/path/to/ai-cost-compass` for a local clone that has been set up with `uv sync --all-extras`. After the package is on PyPI, you can replace `uv run --directory <path> ai-cost-compass-mcp` with `uvx --from ai-cost-compass[mcp] ai-cost-compass-mcp`.

## Two terminals: server in one, client in the other

Terminal 1:

```bash
make serve        # uv run ai-cost-compass-http; listens on http://127.0.0.1:8080/mcp
```

Terminal 2, any of:

```bash
uv run python examples/mcp_http_client.py                       # sample client: tools, estimate, compare
claude mcp add --transport http ai-cost-compass http://127.0.0.1:8080/mcp   # then: claude
curl -s localhost:8080/healthz                                  # plain HTTP, see below
```

The server binds to `127.0.0.1`, so only this machine can reach it. Set `HOST=0.0.0.0` (and `PORT`) only if you mean to expose it.

## Claude Code

Local (stdio, Claude Code starts the server itself):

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

Local HTTP (a server from `make serve`):

```bash
claude mcp add --transport http ai-cost-compass http://127.0.0.1:8080/mcp
```

Self-hosted (HTTP, your own Cloud Run service with IAM):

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

Local HTTP: `"httpUrl": "http://127.0.0.1:8080/mcp"` with no headers.

Self-hosted (streamable HTTP):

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

Run `/mcp` inside Gemini CLI to check that the seven tools are listed.

## Any other MCP client

| Setting | Value |
|---|---|
| stdio command | `uv run --directory /absolute/path/to/ai-cost-compass ai-cost-compass-mcp` (or `python -m ai_cost_compass.server` inside the environment) |
| HTTP URL | `http://127.0.0.1:8080/mcp` locally (`make serve`; host and port from `$HOST` and `$PORT`), or your own `https://<service>.run.app/mcp` |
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
