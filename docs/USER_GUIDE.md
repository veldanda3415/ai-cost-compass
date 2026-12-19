# User guide

This guide is for anyone who wants to know what an AI agent will cost on Google Cloud before building it. It covers installing ai-cost-compass, connecting it to an AI assistant or using it from the command line, what you tell it, and how to read and refine the answer.

ai-cost-compass runs on your own computer. It needs no Google Cloud account, API key or network connection to estimate, and nothing is hosted for you. Prices come from a snapshot of Google's list prices bundled with the tool. It gives **list prices only**: no negotiated or committed-use discounts, credits or taxes.

**Scope.** Phase 1 covers Google Cloud only. AWS, Azure and other AI platforms are planned for later phases; every result says so.

**Contents**

1. [Install](#1-install)
2. [Choose how to use it](#2-choose-how-to-use-it)
3. [Connect an AI assistant (MCP)](#3-connect-an-ai-assistant-mcp)
4. [The MCP service in detail](#4-the-mcp-service-in-detail)
5. [What you provide](#5-what-you-provide)
6. [Reading the result](#6-reading-the-result)
7. [Shaping the cost](#7-shaping-the-cost)
8. [Command line reference](#8-command-line-reference)
9. [HTTP reference](#9-http-reference)
10. [Where the prices come from](#10-where-the-prices-come-from)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. Install

You need:

- **git**
- **Python 3.11 or newer**
- **[uv](https://docs.astral.sh/uv/getting-started/installation/)**, the Python package manager. On macOS or Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`. On Windows: `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`.

Then:

```bash
git clone https://github.com/veldanda3415/ai-cost-compass.git
cd ai-cost-compass
uv sync --all-extras
```

Check that it works:

```bash
uv run ai-cost-compass estimate examples/support_chatbot.json
```

You should see a table of monthly costs ending in a line such as `Total per month  $369.13  $1,191.71  $2,924.01`. Note the full path of the folder you cloned into (`pwd` prints it); the assistant setups below need it. They write it as `/absolute/path/to/ai-cost-compass`.

If you would rather not use uv, `pip install ".[mcp]"` inside any virtual environment works too, and gives the same commands without the `uv run` prefix.

---

## 2. Choose how to use it

| You want to | Use | Section |
|---|---|---|
| Describe the agent in plain English and get an answer | An AI assistant with MCP: Claude Code, Claude Desktop, Gemini CLI or any MCP client | [3](#3-connect-an-ai-assistant-mcp) |
| Keep a request in a file, rerun it and diff results | The command line, `ai-cost-compass` | [8](#8-command-line-reference) |
| Call it from your own program | Local HTTP: `POST /estimate` and friends | [9](#9-http-reference) |
| Use a Google ADK agent instead of an assistant | `agent/cost_architect` | [agent/README.md](../agent/README.md) |

All of them call the same engine, so the same request gives the same figures every way.

---

## 3. Connect an AI assistant (MCP)

MCP (Model Context Protocol) lets an assistant call ai-cost-compass as a set of tools. The assistant turns what you say into a request, the tool does every calculation, and the assistant explains the result. It is told never to compute a figure itself.

There are two ways to connect:

- **stdio (simplest).** The assistant starts the server itself whenever it needs it. Nothing to keep running.
- **Local HTTP.** You start the server in one terminal (`make serve`) and point the assistant at `http://127.0.0.1:8080/mcp`. Handy when several clients share one server, or to watch its log.

### Claude Code

```bash
claude mcp add ai-cost-compass -- uv run --directory /absolute/path/to/ai-cost-compass ai-cost-compass-mcp
```

Add `--scope project` to share it with everyone working in the current project (it is written to `.mcp.json`). Check it with `claude mcp list`.

### Claude Desktop

Open `claude_desktop_config.json` (Settings, Developer, Edit Config; on macOS it is in `~/Library/Application Support/Claude/`, on Windows in `%APPDATA%\Claude\`) and add:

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

Restart Claude Desktop. If it cannot find `uv`, put uv's full path in `command` (`which uv` on macOS or Linux, `where uv` on Windows).

### Gemini CLI

In `~/.gemini/settings.json` (all projects) or `.gemini/settings.json` (one project):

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

Type `/mcp` inside Gemini CLI to check that seven tools are listed.

### Local HTTP, for any client

Terminal 1, from the project folder:

```bash
make serve          # or: uv run ai-cost-compass-http
```

Terminal 2, any of:

```bash
claude mcp add --transport http ai-cost-compass http://127.0.0.1:8080/mcp
uv run python examples/mcp_http_client.py      # a sample client: lists tools, estimates, compares
```

In Gemini CLI use `"httpUrl": "http://127.0.0.1:8080/mcp"` instead of `command` and `args`. Any other MCP client needs only that URL. The server listens on this machine only; set `HOST` and `PORT` to change that, and only expose it if you mean to.

More setups, including a self-hosted copy on Cloud Run, are in [CLIENTS.md](CLIENTS.md).

### What to ask

You can start with just the use case, with no numbers: *"Estimate the cost for a car rental company automating its complete workflow."* The assistant calls `quick_estimate`, which picks the template on the server from your words and prices a **small, a mid-size and a large company** side by side. It returns one written answer that looks the same in every assistant (Claude, Gemini CLI, ADK, Copilot and others).

When you know how busy the agent will be, say so, and the assistant builds one exact estimate. It fills in the rest from a template and tells you what it assumed. For example:

- *"Use ai-cost-compass: a customer support bot answering from our help docs, 2,000 conversations a day, about 6 turns each."*
- *"Same bot, but on a Claude model. What does it cost, and what are the cheapest changes?"*
- *"Which model is cheapest for this workload? Compare all of them."*
- *"A voice assistant for 1,000 calls a day, 10 turns per call."*
- *"Add 200 GiB a month of Pub/Sub to that estimate."*

The two things that move the answer most are **traffic** (conversations per day and turns per conversation) and **the model**. If you know them, say them. If you know more (prompt size, how much is cached, where it runs), say that too.

---

## 4. The MCP service in detail

| | |
|---|---|
| Server name | `ai-cost-compass` (title "AI Cost Compass") |
| stdio command | `uv run --directory <path> ai-cost-compass-mcp` (or `python -m ai_cost_compass.server` inside the environment) |
| HTTP endpoint | `http://127.0.0.1:8080/mcp`, streamable HTTP, stateless, JSON responses |
| Protocol | MCP revision 2026-07-28 (stateless); older clients that use the initialize handshake also work |
| Authentication | None locally |
| Network use | None. Every tool reads the bundled price snapshot |

### Tools

| Tool | You give it | It returns |
|---|---|---|
| `quick_estimate` | `request`: `{use_case, template?, region?}` with the user's own words as `use_case` | For a use case with no volumes: the template picked from the words (and the words that picked it), a small, mid-size and large company priced side by side, the mid-size split by block, cheaper versions, assumptions, what is not included, and `answer_markdown`, the whole answer written by the server. The assistant shows that answer as it is. |
| `list_options` | nothing | Everything a request may contain: the workload fields, the five blocks with their dropdowns, allowed values and defaults, the advanced inputs, the templates, the models with their family and tier. The assistant calls this first. |
| `estimate` | `request` (an [estimate request](#5-what-you-provide)) | Monthly low, likely and high totals; a split by block; every cost line with its quantity, unit price, price source and date; the inputs that drive the cost most; the assumptions in plain sentences; warnings. |
| `compare` | `request` and 1 to 6 `variants`, each `{name, overrides}` where `overrides` is part of a request | The base and each variant ranked by likely monthly total, the change against the base, the lines that changed, and what each variant assumes differently. |
| `compare_models` | `request` and optionally `models` (up to 60 names) | One row per model ranked by likely monthly total, with cost per turn and per conversation and the change against the first model. Models that cannot be priced for this request are listed with the reason. Ranks cost only, never quality. |
| `search_catalog` | `text`, optional `limit` (default 10) | Google Cloud Billing Catalog SKUs matching the text, with SKU id, service, description, unit and price, to add as extras. |
| `pricing_sources` | nothing | The snapshot date, how many prices come from the billing catalog and how many from pricing pages, the pricing pages used, and any known gaps. |

Every tool result carries a short text summary for the assistant and the full structured result. A request with an unknown value fails with a message that lists the allowed values, so the assistant can correct itself.

### Resources

| URI | Content |
|---|---|
| `compass://templates/<name>` | One template's full settings as JSON (for example `compass://templates/support_chatbot`) |
| `compass://price-changelog` | Dated changes to the price snapshot, as Markdown |

---

## 5. What you provide

Whichever way you connect, everything ends up as one **estimate request**: a JSON object. An assistant writes it for you; on the command line or over HTTP you write it yourself. Only `workload` is required; everything else falls back to the template, then to the defaults.

A small but complete request:

```json
{
  "workload": {"template": "document_qa", "conversations_per_day": 500, "turns_per_conversation": 4},
  "blocks": {
    "ai_models": {"preset": {"model": "anthropic:medium", "caching": "heavy"}},
    "compute":   {"preset": {"runs_on": "cloud_run"}}
  }
}
```

Settings are applied in layers, each overriding the one before: **template, then dropdowns, then exact numbers, then added services**.

### 5.1 Workload and template

| Field | Meaning | Default |
|---|---|---|
| `workload.template` | The starting point (table below), or `custom` | `support_chatbot` |
| `workload.size` | Company size: `small`, `mid` or `large` (table below). Sets conversations per day and the data platform together; anything you set yourself still wins | none |
| `workload.conversations_per_day` | Conversations (sessions, calls, documents) per day | from the template |
| `workload.turns_per_conversation` | Model turns per conversation | from the template |
| `workload.days_per_month` | Active days a month | 30 |
| `region` (top level) | Google Cloud region | template's, else `us-central1` |
| `as_of` (top level) | Use the prices in effect on this date | today |

Pick the template closest to your agent. Each one sets sensible usage for its kind of agent; the basis for its numbers is written at the top of its file in [`src/ai_cost_compass/providers/gcp/templates/`](../src/ai_cost_compass/providers/gcp/templates/).

| Template | For | Default traffic | Model | Retrieval | Runs on |
|---|---|---|---|---|---|
| `support_chatbot` | Customer support answering from documents, short chats | 1,000/day × 6 turns | `google:medium` | RAG Engine | Agent Engine |
| `document_qa` | Questions answered with citations from a knowledge base | 500 × 4 | `google:medium` | Vertex AI Search | Cloud Run |
| `workflow_operator` | An agent running business workflows through tools and APIs | 500 × 12 | `google:medium` | none | Cloud Run |
| `research_analyst` | Long research answers over a large corpus, web grounding, BigQuery | 200 × 12 | `google:high` | Vector Search | Agent Engine |
| `multi_agent_orchestrator` | A router, a main model and a reasoning model working together | 1,000 × 6 | `google:medium` (+ low router, high reasoning) | RAG Engine | Agent Engine |
| `coding_assistant` | Long cached code prompts, long answers, some thinking | 300 × 20 | `anthropic:medium` | none | Cloud Run |
| `text_to_sql` | Questions turned into BigQuery SQL, run and explained | 200 × 6 | `google:medium` | none | Agent Engine |
| `voice_agent` | Speech in and out on the Gemini Live API | 1,000 × 10 | `google-live:medium` | RAG Engine | Cloud Run |
| `batch_extraction` | Offline extraction, one call per document, mostly batch | 10,000 × 1 | `google:low` | none | Cloud Run functions |
| `content_generation` | Bulk long texts, mostly batch | 2,000 × 1 | `google:medium` | none | Cloud Run functions |

A **company size** sits between the template and your own settings. It sets the traffic and, for templates that keep business data in BigQuery, the data platform. Turns per conversation and the model stay the template's.

| Size | Conversations a day | BigQuery scanned a month | Stored (active + long-term) | Loaded a day (Storage Write API) | Logging and monitoring |
|---|---|---|---|---|---|
| `small` | 200 (100 to 500) | 1 TB | 1 TB + 2 TB | about 10 GB | basic |
| `mid` | 2,000 (1,000 to 5,000) | 10 TB | 10 TB + 20 TB | about 100 GB | standard |
| `large` | 20,000 (10,000 to 50,000) | 100 TB | 100 TB + 200 TB | about 1 TB | heavy |

Active storage holds roughly the last 90 days of loads; older tables become long-term storage. Batch loads are free, so if you load in batches set `loaded_per_day` to `none`.

### 5.2 Blocks and dropdowns

The cost is split into five blocks. Each has a few dropdowns with plain choices; set only the ones you care about, under `blocks.<block>.preset`.

| Block | Dropdown: choices (default in bold) |
|---|---|
| `ai_models` | `model`: see 5.3 (**google:medium**) · `prompt_size`: small, **medium**, large · `answer_length`: **short**, medium, long · `caching`: none, **some**, heavy · `tier`: **standard**, flex_batch, priority |
| `knowledge` | `retrieval`: none, **rag_engine**, vector_search, bigquery_vector, agent_search · `corpus_size`: 1gb, **10gb**, 100gb, 1tb · `refresh`: **monthly**, weekly, daily · `web_grounding`: **off**, some_turns, every_turn |
| `data` | `bigquery_pricing`: none, **on_demand**, standard_slots, enterprise_slots · `scanned_per_month`: 100gb, **1tb**, 10tb, 100tb · `stored`: 100gb, **1tb**, 10tb, 100tb · `loaded_per_day`: **none**, 10gb, 100gb, 300gb, 1tb · `dashboards`: **none**, looker_studio, looker_studio_pro |
| `compute` | `runs_on`: **agent_engine**, cloud_run, cloud_run_functions, gke_autopilot · `size`: small, **medium**, large · `always_on`: **scale_to_zero**, one_warm, two_warm · `seconds_per_turn`: 2, **5**, 15 |
| `network_ops` | `exposure`: **public_lb**, internal_only, api_gateway · `private_link`: **none**, ha_vpn, interconnect · `egress`: **low**, medium, high · `observability`: **basic**, standard, heavy |

A template changes some of these defaults (the table in 5.1 shows the main ones). Templates that keep business data in BigQuery (`workflow_operator`, `multi_agent_orchestrator`, `batch_extraction`, `text_to_sql`, `research_analyst`) start at 10 TB scanned a month over 10 TB stored; `support_chatbot` at 1 TB. `uv run ai-cost-compass options`, or the `list_options` tool, always shows the current list.

### 5.3 Models

The `model` dropdown takes any of three forms:

- **A tier**, `<family>:<tier>`, such as `google:medium`, `anthropic:low` or `openai:high`. This is the recommended form: it always means the current model at that price level, so it stays up to date when the price snapshot changes. In each family only the newest version of each model line counts; `high` is the most expensive of those, `low` the cheapest, `medium` the one in the middle. Tiers rank price, not quality.
- **An alias**, such as `claude-sonnet`, `gemini-flash`, `gpt`, `llama` or `deepseek`.
- **An exact model id**, such as `claude-sonnet-5-5` or `gemini-2.5-flash`.

Families: `google`, `anthropic`, `openai`, `xai`, `meta`, `llama`, `gpt-oss`, `gemma`, `deepseek`, `qwen`, `glm`, `kimi`, `minimax`, `mistral`, and `google-live` (Gemini Live API, for speech). `uv run ai-cost-compass options` prints which model fills each tier today.

Partner and open models (Claude, GPT, Llama and the rest) are priced on Vertex AI's global endpoint. If you set a regional endpoint they may not be offered there, and the estimate says so.

### 5.4 Exact numbers (advanced)

When you know a number better than the dropdown's guess, set it under `blocks.<block>.advanced`:

```json
"ai_models": {
  "preset": {"model": "claude-sonnet"},
  "advanced": [
    {"item": "model.input_tokens_per_turn", "quantity": {"low": 2000, "likely": 4000, "high": 8000}},
    {"item": "model.cache_hit_share", "quantity": 0.6}
  ]
}
```

A quantity is either one number (used as low, likely and high) or `{"low", "likely", "high"}`. Shares are fractions: `0.6` means 60%. Useful ones:

| Item | Meaning |
|---|---|
| `model.input_tokens_per_turn`, `model.output_tokens_per_turn` | Prompt and answer size per model call |
| `model.thinking_tokens_per_turn` | Reasoning tokens, billed as output |
| `model.cache_hit_share`, `model.cache_write_share` | Share of input read from, and written to, the context cache |
| `model.batch_share` | Share of turns sent through batch processing (cheaper, slower) |
| `model.long_context_share` | Share of turns with very long prompts, which some models price higher |
| `model.audio_input_seconds_per_turn`, `model.audio_output_seconds_per_turn` | Speech per turn, for Live API models |
| `knowledge.retrievals_per_turn`, `knowledge.corpus_gb` | RAG lookups per turn and corpus size |
| `bigquery.scanned_tb_per_month`, `bigquery.storage.active_gb` | BigQuery usage |
| `compute.seconds_per_turn`, `compute.min_instances` | Busy time per turn and always-on instances |
| `network.egress.internet_gb`, `ops.logging_ingest_gb` | Traffic out and logs |

`options` lists every item for every block. Using a model per role (a cheap router in front of the main model) looks like this:

```json
{"item": "model.role.router.share", "quantity": 1, "attributes": {"model": "google:low"}}
```

### 5.5 Other Google Cloud services (extras)

To add any service the blocks do not cover, find its SKU and add it under `extras`:

```bash
uv run ai-cost-compass search "pub sub"
```

```json
"extras": [{"catalog_service": "Pub/Sub", "sku_id": "027D-B6C7-CCA2", "quantity": 200, "unit": "GiB"}]
```

The unit may differ from the SKU's (GiB against TiB, for example); it is converted.

---

## 6. Reading the result

```text
Block                            Low     Likely        High  Share
-------------------------  ---------  ---------  ----------  -----
AI models                    $318.60    $842.40   $2,610.00    26%
Knowledge and RAG            $700.18  $2,387.95   $9,679.30    73%
...
Total per month            $1,042.92  $3,262.60  $12,334.39
Per conversation               $0.07      $0.22       $0.82
One-time setup             $1,500.00  $3,750.00   $6,750.00
```

- **Low, likely, high.** Prices are fixed; usage is not. Every usage figure has a low, likely and high value, and the whole bill is computed three times: a quiet month, a typical month and a busy month. Plan on *likely*; budget against *high*.
- **Share** is each block's part of the likely total. Start optimizing with the biggest block.
- **One-time setup** is cloud charges paid once, not every month, such as embedding the whole knowledge corpus the first time. It is not part of the monthly total.
- **Assumptions** lists, in plain sentences, every input the estimate rests on and where it came from: `set in the request`, `template default`, or the dropdown that set it (`preset caching = heavy`). Check this list first: a wrong assumption is the usual reason an estimate is off.
- **Top drivers** are the inputs that move the total most between low and high. Pinning those down narrows the range fastest.
- **Biggest line** is the single most expensive cost line.
- **Warnings** flag things to know: a wide range, a model missing a batch or cache price (the normal price is used instead), a rate Google does not publish (that line is left out, so the total is too low), and so on.

`--json` on the command line, the structured MCP result, and the HTTP response all give the full detail, down to each line's unit price, the pricing page it came from and the date it was checked. The fields are specified in [CONTRACT.md](CONTRACT.md).

---

## 7. Shaping the cost

### Try what-ifs with `compare`

A variant is the part of a request you would change. Up to six at once:

```bash
echo '{"blocks": {"ai_models": {"preset": {"model": "google:low"}}}}' > cheaper_model.json
echo '{"blocks": {"ai_models": {"preset": {"caching": "none"}}}}'    > no_caching.json
uv run ai-cost-compass compare my_agent.json \
  --variant cheaper-model=cheaper_model.json --variant no-caching=no_caching.json
```

```text
Rank  Variant              Low     Likely        High  Delta (likely)
-     base           $1,042.92  $3,262.60  $12,334.39
1     cheaper-model    $794.70  $2,590.12  $10,201.39        -$672.48
2     no-caching     $1,624.32  $4,220.20  $14,044.39         $957.60

What each variant changes:
  cheaper-model: Main model: gemini-3.5-flash-lite (asked for as google:low; set in the request).
  no-caching: Share of input tokens served from the context cache: 0% (preset caching = none).
```

Changes that usually save the most: a cheaper model tier, more context caching, batch processing for work that can wait, Cloud Run instead of Agent Engine for spiky traffic, and BigQuery editions instead of on-demand for heavy scanning.

### Pick a model with `compare_models`

```bash
uv run ai-cost-compass compare-models my_agent.json                         # every family's tiers
uv run ai-cost-compass compare-models my_agent.json --model anthropic:medium --model google:medium --model llama
```

With no list, your request's own model comes first, then every family's high, medium and low tier; each row shows the change against that first model. It ranks **cost only**. Before switching, check answer quality on your own test questions.

---

## 8. Command line reference

Run each with `uv run` from the project folder. Add `--json` to any of them for the full structured result.

| Command | Does |
|---|---|
| `ai-cost-compass quick "USE CASE" [--template NAME]` | Prices a use case in words at every company size and prints the same answer `quick_estimate` gives |
| `ai-cost-compass options` | Lists templates, blocks, dropdowns, advanced items, models and today's model tiers |
| `ai-cost-compass estimate FILE` | Estimates a request file |
| `ai-cost-compass compare FILE --variant NAME=PATH ...` | Compares the request with up to six variant files |
| `ai-cost-compass compare-models FILE [--model NAME ...]` | Ranks models on the request. `FILE` may also be `{"request": {...}, "models": [...]}` |
| `ai-cost-compass search TEXT [--limit N]` | Finds Billing Catalog SKUs for extras |
| `ai-cost-compass sources` | Shows where the prices come from and the snapshot date |

`--snapshot PATH` (before the command) prices against another snapshot file instead of the bundled one.

Examples to start from are in [`examples/`](../examples/): `support_chatbot.json` (every dropdown spelled out) and `compare_models.json`.

---

## 9. HTTP reference

`make serve` (or `uv run ai-cost-compass-http`) serves these on `http://127.0.0.1:8080`, next to the MCP endpoint `/mcp`:

| Route | Body or query | Returns |
|---|---|---|
| `POST /quick-estimate` | `{"use_case": "...", "template": null, "region": null}` | the quick estimate, with `answer_markdown` |
| `POST /estimate` | an estimate request | the estimate result |
| `POST /compare` | `{"request": {...}, "variants": [{"name": "...", "overrides": {...}}]}` | the comparison |
| `POST /compare-models` | `{"request": {...}, "models": [...]}` (`models` optional) | the model ranking |
| `GET /options` | none | the same as `list_options` |
| `GET /catalog?q=TEXT&limit=N` | none | catalog search results |
| `GET /healthz` | none | `{"status": "ok", ...}` |

```bash
curl -s -X POST -H 'content-type: application/json' \
  --data @examples/support_chatbot.json http://127.0.0.1:8080/estimate
```

A request that is not valid returns HTTP 422 with what is wrong and the allowed values. JSON Schemas for every request and result are in [`schema/`](../schema/).

---

## 10. Where the prices come from

Every price is a Google Cloud list price, taken either from the Cloud Billing Catalog API or from Google's public pricing page, and each line records which, with the source and the date it was checked. A price Google does not publish is left empty, and an estimate that needs it says so rather than guessing. `ai-cost-compass sources` shows the details; `compass://price-changelog` (or [rates/PRICE_CHANGELOG.md](../rates/PRICE_CHANGELOG.md)) lists what changed and when.

The snapshot is updated by the maintainers (`make refresh`, which needs a Google Cloud API key in a git-ignored `.env`). To get newer prices, pull the latest version of the repository and run `uv sync --all-extras` again.

---

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| The assistant does not show the tools | Use the full path in `--directory`; restart the assistant (Claude Desktop needs a full restart); run `claude mcp list` or `/mcp` in Gemini CLI to see the server's status. |
| `uv: command not found` in Claude Desktop | Desktop apps do not read your shell profile. Put uv's full path in `"command"`. |
| The first call is slow | The first `uv run` installs the environment. Run `uv sync --all-extras` once beforehand. |
| `Connection refused` on port 8080 | `make serve` is not running, or another program uses the port: start it with `PORT=8090 make serve` and use that port. |
| Behind a corporate proxy, local calls fail | Exclude localhost from the proxy: `curl --noproxy '*' ...`, or set `NO_PROXY=127.0.0.1,localhost`. |
| "unknown value" or HTTP 422 | The message lists the allowed values. `ai-cost-compass options` shows them all. |
| A model is "skipped" in `compare_models` | It has no price for something your request needs, such as a regional endpoint or audio. The reason is given; the other models are still ranked. |
| The total looks too low | Check for an `unpriced_rates` warning (a price Google does not publish is left out) and read the assumptions list for a wrong input. |
| The range is very wide | Look at the top drivers and set those inputs as exact numbers (section 5.4). |

Found something wrong, or a service you need is missing? Open an issue on the repository.
