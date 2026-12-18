# ai-cost-compass

Know what an AI agent, and the data platform around it, will cost per month before you build it.

ai-cost-compass gives a **low, likely and high** monthly range for an AI agent workload, split into five blocks: AI models, knowledge and RAG, data and analytics, compute and runtime, and networking and operations. Every line is traced to a list price, its source page and the date it was checked. The first provider is **Google Cloud**, and the design leaves room for other clouds.

> **Status: first build done; prices not yet verified.** The engine, the MCP server, the HTTP routes and the ADK agent are built and tested. Every real rate in `rates/gcp/` is still a placeholder (`price_usd: null`), waiting for a human to copy it from Google's pricing page and stamp it (human step H1 in `TASKS.md`). Until then, estimates count those lines as zero, list them as unpriced and warn about it. Treat totals as **not yet meaningful**.

## Quick start

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/). From a clone:

```bash
git clone https://github.com/veldanda3415/ai-cost-compass.git
cd ai-cost-compass
uv sync --all-extras
uv run ai-cost-compass estimate examples/support_chatbot.json
```

To run it without a project environment, use `uvx`:

```bash
uvx --from . ai-cost-compass sources
```

Or install it with pip into any virtual environment:

```bash
python3 -m venv .venv-pip && . .venv-pip/bin/activate
pip install ".[mcp]"
ai-cost-compass search "pub sub"
```

After the first PyPI release (human step H5), `uvx ai-cost-compass` and `pip install ai-cost-compass` will work without a clone.

## Your first estimate

```bash
uv run ai-cost-compass options                                   # templates, blocks, dropdowns, models
uv run ai-cost-compass estimate examples/support_chatbot.json    # table
uv run ai-cost-compass estimate examples/support_chatbot.json --json
uv run ai-cost-compass search "pub sub"                          # Billing Catalog SKUs to add as extras
uv run ai-cost-compass sources                                   # where the prices come from
```

The example request, [`examples/support_chatbot.json`](examples/support_chatbot.json), describes a support bot with 2,000 conversations a day and 6 turns each. It runs on Gemini Flash with some context caching, uses RAG Engine over a 10 GB corpus, scans 1 TB a month in BigQuery on demand, runs on Agent Engine, sits behind a public load balancer with an HA VPN back to the office, and adds 200 GiB of Pub/Sub:

```json
{
  "schema_version": "1.0",
  "provider": "gcp",
  "region": "us-central1",
  "workload": {"template": "support_chatbot", "conversations_per_day": 2000, "turns_per_conversation": 6},
  "blocks": {
    "ai_models": {"preset": {"model": "gemini-flash", "caching": "some"},
                  "advanced": [{"item": "gemini.thinking_tokens_per_turn",
                                "quantity": {"low": 0, "likely": 500, "high": 1500}}]},
    "knowledge": {"preset": {"retrieval": "rag_engine", "corpus_size": "10gb"}},
    "data":      {"preset": {"bigquery_pricing": "on_demand", "scanned_per_month": "1tb"}},
    "compute":   {"preset": {"runs_on": "agent_engine"}},
    "network_ops": {"preset": {"exposure": "public_lb", "private_link": "ha_vpn"}}
  },
  "extras": [{"catalog_service": "Pub/Sub", "sku_id": "picked-from-search", "quantity": 200, "unit": "GiB"}]
}
```

(The file in `examples/` spells out every dropdown; anything you leave out takes the template's default.)

With the current snapshot, where no rate has been verified yet, the output looks like this:

```text
Estimated monthly cost in USD (snapshot 2026-12-17, as of 2026-12-17)

Block                        Low  Likely   High  Share
-------------------------  -----  ------  -----  -----
AI models                  $0.00   $0.00  $0.00     0%
Knowledge and RAG          $0.00   $0.00  $0.00     0%
...
Total per month            $0.00   $0.00  $0.00

Top drivers:
  gemini.input_tokens_per_turn (ai_models): unpriced
Unpriced lines: 28
Warnings:
  [unpriced_rates] 28 lines use rates that are not filled in yet; they count as zero, so the totals are too low until those rates are verified.
```

Once H1 is done, the same command prints real amounts for each block. The `--json` form returns the full `EstimateResult`, described in [`docs/CONTRACT.md`](docs/CONTRACT.md): per-block and per-line low/likely/high, the rate id, unit price, source page and verification date for every line, the top drivers, the biggest line, warnings, and an echo of the resolved request.

## Use it from an MCP client

The MCP server has five tools: `estimate`, `compare`, `list_options`, `search_catalog` and `pricing_sources`. It also offers the templates and the price changelog as resources. It speaks MCP protocol revision 2026-07-28 (stateless) and still answers older clients.

**Claude Code**

```bash
claude mcp add ai-cost-compass -- uv run --directory /absolute/path/to/ai-cost-compass ai-cost-compass-mcp
```

**Claude Desktop** (`claude_desktop_config.json`)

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

**Gemini CLI** (`~/.gemini/settings.json`)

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

Then ask in plain English, for example: *"What would a support bot for 2,000 users a day on Gemini Flash with RAG cost per month?"* For the deployed HTTP server and its identity tokens, see [`docs/CLIENTS.md`](docs/CLIENTS.md).

The same server runs over stateless streamable HTTP with `uv run ai-cost-compass-http`. It serves `/mcp` plus plain JSON routes: `POST /estimate`, `POST /compare`, `GET /options`, `GET /catalog?q=&limit=` and `GET /healthz`. [`deploy/cloud_run/`](deploy/cloud_run/README.md) holds the container and a Cloud Run deploy script. [`agent/`](agent/README.md) holds an ADK agent (`cost_architect`) that turns a description into a request and explains the result.

## How the ranges work

The uncertainty is in usage, not in list prices, so every quantity (tokens per turn, seconds per turn, GB scanned and so on) has a low, likely and high value.

- **Three full runs.** The engine prices the whole bill three times: once with every quantity at its low value, once at likely, once at high. Each run applies free tiers and tiered prices from scratch, so the high total is the bill for a plausible busy month, not the sum of each line's worst case.
- **Plausible bounds.** Each quantity knows whether more of it costs more or less (its cost direction). The low run takes the cheap end of every quantity, the high run the costly end.
- **Drivers.** For the top three quantities, the result says how much the monthly total swings between their low and high values while everything else stays at likely. Those are the numbers worth pinning down first.
- **Warnings.** The result warns when the range is wide (high more than three times low), when a rate changes within 90 days of `as_of`, when rates are unpriced, and when a quantity is outside its sensible bounds.

## The five blocks and advanced items

| Block | Dropdowns | Examples of advanced items |
|---|---|---|
| AI models | model, prompt size, answer length, caching, tier | tokens per turn, thinking tokens, cache hit share, long-context share, router/main/reasoning roles, batch share |
| Knowledge and RAG | retrieval, corpus size, refresh, web grounding | embedding model, chunks stored, retrievals per turn, grounding queries |
| Data and analytics | BigQuery pricing, scanned per month, stored, dashboards | slots baseline and autoscale, long-term storage, streaming, Cloud Storage classes, Looker Studio Pro seats |
| Compute and runtime | runs on, size, always on, seconds per turn | vCPU and memory, warm instances, sessions and Memory Bank, tool services |
| Networking and operations | exposure, private link, egress, observability | VPN tunnels, Interconnect, Cloud NAT, Model Armor, logging and tracing volume |

Each dropdown value sets a group of quantities. You can override any single quantity under `advanced`. Anything not covered by the blocks can be added under `extras` from the Cloud Billing Catalog (`search_catalog`). `uv run ai-cost-compass options` lists everything, and the full list is in [`docs/CONTRACT.md`](docs/CONTRACT.md) and [`docs/COST_MODEL.md`](docs/COST_MODEL.md).

## Disclaimer

Estimates use Google Cloud **list prices as of the snapshot date**. They do not include negotiated discounts, committed use discounts, credits or taxes. Your real bill depends on real usage. This is not an official Google tool and is not affiliated with Google.

## Found a wrong rate?

Open an issue with the rate id (shown on every line of the result), the price you expected, and a link to the Google pricing page that shows it. Or fix it yourself as described in [`CONTRIBUTING.md`](CONTRIBUTING.md#add-or-fix-a-rate). Every price change goes into [`rates/PRICE_CHANGELOG.md`](rates/PRICE_CHANGELOG.md).

## Roadmap

- A web page with the same dropdowns, served from the same HTTP routes (next phase).
- Other clouds and model providers behind the same request and result.
- Provisioned throughput for Gemini.
- Committed use discounts and BigQuery commitments as an option on top of list prices.

## Documents

| File | What it holds |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, what runs where, repository layout |
| [`docs/CONTRACT.md`](docs/CONTRACT.md) | The request JSON, the options file, the result, MCP tools and HTTP routes |
| [`docs/COST_MODEL.md`](docs/COST_MODEL.md) | Rate records and the pricing rules for each block, free tiers, ranges, drivers, compare |
| [`docs/CLIENTS.md`](docs/CLIENTS.md) | MCP client configurations, local and deployed |
| [`docs/BUILD_REPORT.md`](docs/BUILD_REPORT.md) | What the first build did, what it could not check, and the human steps left |
| [`TASKS.md`](TASKS.md) | 30 numbered build tasks plus 7 human steps, each with files, details and checks |
| [`PROMPT.md`](PROMPT.md) | The single prompt to paste into Claude Code |
| [`CLAUDE.md`](CLAUDE.md) | Rules every coding session follows |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Adding rates, templates and providers; running checks |

## Building with Claude Code

```bash
git clone https://github.com/veldanda3415/ai-cost-compass.git
cd ai-cost-compass
claude
```

Paste the prompt from [`PROMPT.md`](PROMPT.md). Claude Code works through `TASKS.md` in order on a branch, runs each task's checks, updates the status table, and opens a pull request at the end. Assign or check any task by editing its row in the status table in `TASKS.md`.

## Licence

Apache-2.0. See [`LICENSE`](LICENSE).
