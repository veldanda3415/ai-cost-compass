# ai-cost-compass

Know what an AI agent, and the data platform around it, will cost per month before you build it.

ai-cost-compass gives a **low, likely and high** monthly range for an AI agent workload, split into five blocks: AI models, knowledge and RAG, data and analytics, compute and runtime, and networking and operations. Every line is traced to a list price, its source page and the date it was checked. The first provider is **Google Cloud**, and the design leaves room for other clouds.

> **Phase 1: Google Cloud only.** AWS, Azure and other AI platforms are planned for later phases. Every result carries this note.

> **Status: Phase 1 release, prices still being reviewed.** 429 of the 436 Google Cloud rates are list prices: 340 come straight from the Cloud Billing Catalog API, 89 from Google's pricing pages, each with its source and the date it was checked. They cover 10 Gemini models and 32 partner and open models served per token (Claude, GPT, Llama, Mistral, DeepSeek, Qwen and more), plus the data, compute, networking and operations services around them. Seven stay empty because Google publishes no price for them (Gemini 2.5 batch-mode cached input, and text-embedding-005, which is priced per character); estimates that use them say so. The usage presets behind each dropdown are first-pass numbers to be tuned. It runs on your machine: nothing is hosted.

> **New here?** The [user guide](docs/USER_GUIDE.md) walks through installing, connecting an AI assistant over MCP, what to tell it, and how to read and refine the result.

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

No numbers yet? Describe the use case in words and get a small, a mid-size and a large company side by side:

```bash
uv run ai-cost-compass quick "car rental company automating its complete workflow"
```

The template is picked on the server from your words, so an AI assistant calling the `quick_estimate` tool gets the same answer in every client.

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
                  "advanced": [{"item": "model.thinking_tokens_per_turn",
                                "quantity": {"low": 0, "likely": 500, "high": 1500}}]},
    "knowledge": {"preset": {"retrieval": "rag_engine", "corpus_size": "10gb"}},
    "data":      {"preset": {"bigquery_pricing": "on_demand", "scanned_per_month": "1tb"}},
    "compute":   {"preset": {"runs_on": "agent_engine"}},
    "network_ops": {"preset": {"exposure": "public_lb", "private_link": "ha_vpn"}}
  },
  "extras": [{"catalog_service": "Pub/Sub", "sku_id": "027D-B6C7-CCA2", "quantity": 200, "unit": "GiB"}]
}
```

(The file in `examples/` spells out every dropdown; anything you leave out takes the template's default.)

The output looks like this (snapshot 2026-12-18; the assumptions list is cut short here):

```text
Estimated monthly cost in USD (snapshot 2026-12-18, as of 2026-12-17)

Block                          Low     Likely       High  Share
-------------------------  -------  ---------  ---------  -----
AI models                  $179.10    $911.52  $2,389.68    76%
Knowledge and RAG            $8.58     $40.20    $179.55     3%
Data and analytics          $20.99     $32.76     $62.56     3%
Compute and runtime         $61.83    $103.24    $165.57     9%
Networking and operations   $91.21     $96.57    $119.22     8%
Added services               $7.42      $7.42      $7.42     1%
Total per month            $369.13  $1,191.71  $2,924.01
Per conversation             $0.01      $0.02      $0.05
One-time setup             $150.00    $375.00    $675.00

Assumptions:
  - Template: support_chatbot (set in the request).
  - Conversations per day: 2,000 conversations (set in the request).
  - Main model: gemini-2.5-flash (asked for as gemini-flash; set in the request).
  - Share of input tokens served from the context cache: 30% (10% to 50%; preset caching = some).
  ...

Top drivers:
  model.thinking_tokens_per_turn (ai_models): $1,350.00
  model.output_tokens_per_turn (ai_models): $360.00
  model.input_tokens_per_turn (ai_models): $354.78
Biggest line: gemini-2.5-flash output tokens, thinking included (main, standard, le_200k) ($675.00)
Warnings:
  [wide_range] The high estimate is more than 3x the low estimate. The biggest driver is model.thinking_tokens_per_turn.
```

The `--json` form returns the full `EstimateResult`, described in [`docs/CONTRACT.md`](docs/CONTRACT.md): per-block and per-line low/likely/high, the rate id, unit price, source page and verification date for every line, the top drivers, the biggest line, warnings, and an echo of the resolved request.

## Use it from an MCP client

The MCP server has seven tools: `quick_estimate`, `estimate`, `compare`, `compare_models`, `list_options`, `search_catalog` and `pricing_sources`. It also offers the templates and the price changelog as resources. It speaks MCP protocol revision 2026-07-28 (stateless) and still answers older clients.

**Opening the clone is enough** for Claude Code (`.mcp.json`), VS Code with Copilot (`.vscode/mcp.json`), Cursor (`.cursor/mcp.json`), Kiro (`.kiro/settings/mcp.json`) and Gemini CLI (`.gemini/settings.json`): each starts the server itself over stdio, and you approve it on first use. See [`docs/CLIENTS.md`](docs/CLIENTS.md#already-set-up-in-the-repo). For a client outside the repo, use the snippets below.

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

Then ask in plain English. A use case with no numbers, such as *"estimate the cost for a car rental company automating its workflow"*, gets the `quick_estimate` answer with small, mid-size and large companies side by side, the same in every client. With numbers, such as *"What would a support bot for 2,000 users a day with RAG cost per month? Which model is cheapest for it?"*, the assistant builds a full request. The [user guide](docs/USER_GUIDE.md#3-connect-an-ai-assistant-mcp) has more on what to ask and what each tool does.

### Run the server in one terminal, connect from another

The same server also runs over stateless streamable HTTP on this machine. Start it in one terminal:

```bash
make serve            # http://127.0.0.1:8080/mcp, plus POST /quick-estimate, POST /estimate,
                      # POST /compare, POST /compare-models, GET /options,
                      # GET /catalog?q=&limit= and GET /healthz
```

Then connect from a second terminal, either with the sample client:

```bash
uv run python examples/mcp_http_client.py          # lists the tools, estimates, compares
```

or from Claude Code:

```bash
claude mcp add --transport http ai-cost-compass http://127.0.0.1:8080/mcp
```

It listens on `127.0.0.1` only; set `HOST` and `PORT` to change that. If somebody hosts the server, point the same client or `claude mcp add` at their URL instead. More client setups are in [`docs/CLIENTS.md`](docs/CLIENTS.md).

[`agent/`](agent/README.md) holds an ADK agent (`cost_architect`) that turns a description into a request and explains the result; it can start the server itself or use the one from `make serve`.

### Hosting it yourself (optional)

Nothing here is hosted for you. [`deploy/cloud_run/`](deploy/cloud_run/README.md) holds a container and a Cloud Run deploy script, and [`deploy/agent_engine/`](deploy/agent_engine/README.md) an Agent Engine deploy script, for anyone who wants to run their own copy. Both cost money while they run.

## Keeping prices current

Prices live in `rates/gcp/*.yaml`. Rows that name a Billing Catalog SKU are refreshed from the Cloud Billing Catalog API:

```bash
cp .env.example .env      # then set GCP_PRICING_API_KEY (an API key restricted to the Cloud Billing API)
make refresh              # rewrites changed prices in rates/gcp, rebuilds the snapshot, checks it
git diff rates/           # review what Google changed before committing
```

List prices change a few times a year, not daily, so a weekly refresh is plenty; the `Refresh prices` GitHub workflow does the same every Monday and opens a pull request. Estimating never calls the network: it reads the snapshot bundled with the package.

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
- Other clouds (AWS, Azure) and AI platforms behind the same request and result: Phase 1 is Google Cloud only.
- Provisioned throughput for Gemini.
- Committed use discounts and BigQuery commitments as an option on top of list prices.

## Documents

| File | What it holds |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, what runs where, repository layout |
| [`docs/CONTRACT.md`](docs/CONTRACT.md) | The request JSON, the options file, the result, MCP tools and HTTP routes |
| [`docs/COST_MODEL.md`](docs/COST_MODEL.md) | Rate records and the pricing rules for each block, free tiers, ranges, drivers, compare |
| [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) | Install, connect, what to provide, reading and refining results |
| [`docs/CLIENTS.md`](docs/CLIENTS.md) | MCP client configurations, local and deployed |
| [`docs/BUILD_REPORT.md`](docs/BUILD_REPORT.md) | What each build did, what it could not check, and what is left for a human |
| [`TASKS.md`](TASKS.md) | Numbered build tasks plus the human steps, each with files, details and checks |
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

MIT. See [`LICENSE`](LICENSE).
