# cost_architect: the ADK agent

`cost_architect` is a Gemini agent built with [google-adk](https://google.github.io/adk-docs/) (2.17). It turns a plain-English description of an AI agent into an `EstimateRequest`, calls the ai-cost-compass MCP tools, and explains the result:

1. If you give no volumes (no conversations a day, no data sizes), it calls `quick_estimate` with your own words and shows the answer exactly as returned: small, mid-size and large companies side by side, the same answer every other client gets.
2. Otherwise it calls `list_options`, picks the closest template and sets the company size and the five blocks' dropdowns from what you said.
3. It asks at most two questions, and only when the traffic or the model is unknown.
4. It calls `estimate`, then calls `compare` with two or three cheaper variants (Flash-Lite, more caching, Cloud Run instead of Agent Engine, BigQuery editions instead of on-demand). If you ask which model to use, it calls `compare_models`.
5. It replies with the monthly low, likely and high totals, the biggest block, the top savings ("saves $X"), its assumptions, and the Phase 1 scope note (Google Cloud only).

Every number comes from a tool result; the agent never does arithmetic itself. The figures are list prices as of the snapshot date.

## Run it locally

```bash
uv sync --all-extras
cp agent/cost_architect/.env.example agent/cost_architect/.env   # then fill it in
uv run adk web agent        # browser dev UI from ADK
# or
uv run adk run agent/cost_architect
```

By default the agent starts the MCP server itself over stdio. To use a server you started in another terminal with `make serve`, set `COMPASS_MCP_URL=http://127.0.0.1:8080/mcp` in `agent/cost_architect/.env`.

You need a Gemini API key (`GOOGLE_API_KEY`) or Vertex AI credentials (`GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` and `gcloud auth application-default login`). Calls to the model are billed to that account.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `COMPASS_AGENT_MODEL` | `gemini-3.5-flash` | Model the agent runs on |
| `COMPASS_MCP_URL` | unset | Unset: start `ai-cost-compass-mcp` locally over stdio. Set: use streamable HTTP at this URL, for example `http://127.0.0.1:8080/mcp` from `make serve`, or your own hosted `https://<service>.run.app/mcp` |
| `COMPASS_MCP_AUDIENCE` | unset | When set, every MCP request carries a Google identity token for this audience (the Cloud Run service URL) |

To host your own copy on Agent Engine (optional), see `deploy/agent_engine/README.md`. To run the evaluation cases, see `agent/eval/README.md`.
