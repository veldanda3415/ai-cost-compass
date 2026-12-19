# Architecture

ai-cost-compass answers one question before anyone builds: what will this AI agent, and the data platform around it, cost per month? It answers with a low, likely and high range, broken down into five blocks, with every line traced to a rate, a source page and the date the rate was checked.

The first provider is Google Cloud. **Phase 1 covers Google Cloud only**; AWS, Azure and other AI platforms are planned for later phases, and every result says so. Names and module boundaries stay cloud-generic so a second provider can be added later without changing the contract.

## One engine, three ways in

```
                 +--------------------------------------------+
  MCP client --> |  MCP server (stdio or stateless HTTP)       |
  (Claude Code,  |  tools: quick_estimate, estimate, compare,  |
   Gemini CLI,   |         compare_models, list_options,       |
   VS Code ...)  |         search_catalog, pricing_sources     |
                 +----------------------+---------------------+
                                        |
  ADK agent  ---(MCP over HTTP/stdio)---+
  (local, or Agent Engine if you host)  |
                                        v
                 +--------------------------------------------+
  Web page   --> |  HTTP routes: POST /quick-estimate,        |   (web page is a later phase)
  (later)        |   POST /estimate, /compare, /compare-models,|
                 |   GET /options, GET /catalog                |
                 +----------------------+---------------------+
                                        |
                                        v
                 +--------------------------------------------+
                 |  Engine (plain Python, no AI, no network)    |
                 |   resolve -> price x3 -> drivers -> result   |
                 +----------------------+---------------------+
                                        |
                                        v
                 +--------------------------------------------+
                 |  Bundled price snapshot (JSON)               |
                 |   curated rates + Billing Catalog SKUs       |
                 +--------------------------------------------+
```

Every door builds the same `EstimateRequest` JSON and gets the same `EstimateResult` back, so the numbers never drift between doors. For a use case given only in words, `quick_estimate` goes one step further: the server picks the template from the words and writes the whole answer (`answer_markdown`), so every client shows the same text, not just the same numbers.

## Components

### 1. Contract (`src/ai_cost_compass/request.py`, `result.py`, `options.py`)

Pydantic v2 models for the request, the options file and the result. The JSON Schemas in `schema/` are exported from these models and checked for drift in CI. Details: `docs/CONTRACT.md`.

### 2. Provider data (`src/ai_cost_compass/providers/gcp/`)

- `options.yaml`: the workload row, the five blocks, their dropdowns, allowed values, defaults, the quantities each dropdown value sets (low, likely, high, unit, cost direction), and each block's advanced items.
- `templates/*.yaml`: workload templates (support chatbot, workflow operator, research analyst, multi-agent orchestrator, batch extraction, document Q&A, coding assistant, text to SQL, voice agent, content generation), each with the `keywords` that `quick_estimate` matches.
- Company sizes (`small`, `mid`, `large`) in `options.yaml` set traffic and the data platform together, and the model families with their high, medium and low tiers (`src/ai_cost_compass/model_tiers.py` works the tiers out from price and version).
- `rate_map.yaml`: which rate ids price each billable item.

### 3. Rates and snapshot (`rates/gcp/`, `src/ai_cost_compass/pricing/`, `scripts/`)

- Curated rate YAML files, one row per price. Rows with `prefer: catalog` are refreshed from the Cloud Billing Catalog API by `scripts/refresh_rates.py` (`make refresh`); the rest are read from Google's pricing pages and stamped with the page, the date and who read it. A human reviews every price change.
- A build-time client for the public Cloud Billing Catalog API that pulls SKUs for an allow-list of services.
- A build script that merges both into `src/ai_cost_compass/data/snapshot.json` with a `snapshot_date`.
- A store that looks up a rate by id and date and lists rates that change soon.
- A weekly GitHub Action that rebuilds the snapshot and opens a pull request with the diff.

### 4. Engine (`src/ai_cost_compass/engine/`)

Plain, deterministic, stateless Python:

1. **Resolve**: template defaults, then dropdown presets, then advanced quantities, then added services. Output: a flat list of quantity lines, each tagged with block, item, unit, low, likely, high, cost direction and source (template, preset or user).
2. **Price**: per-block calculators turn quantity lines into billable lines, then the pricing core applies rates, monthly free tiers and tiered prices.
3. **Three runs**: the whole bill is priced at the cheap end, likely, and the costly end of every quantity. Free tiers are applied inside each run.
4. **Drivers**: one input at a time moves from low to high; the top three by change in the monthly total are reported.
5. **Compare**: variants are partial requests merged over a base, priced and ranked. `compare_models` prices one workload on several models.
6. **Quick estimate**: a use case in words is priced at every company size, cheaper versions are tried on the mid-size one, and the answer is written as markdown on the server.
7. **Assumptions**: every result lists each quantity it used in plain language, with where it came from (request, preset or template default).

Details: `docs/COST_MODEL.md`.

### 5. MCP server (`src/ai_cost_compass/server.py`, `http_app.py`)

One codebase, two transports: stdio for laptops and stateless streamable HTTP on this machine (`make serve`) or for anyone who hosts their own copy, using the MCP Python SDK release that supports protocol revision 2026-07-28 (no protocol sessions, no initialize handshake, `server/discover` supported). The HTTP app also serves plain `POST /quick-estimate`, `POST /estimate`, `POST /compare`, `POST /compare-models`, `GET /options`, `GET /catalog` and `GET /healthz` routes for the later web page. It binds to `127.0.0.1` by default.

### 6. ADK agent (`agent/cost_architect/`)

A Gemini agent built with google-adk. It shows the `quick_estimate` answer as it is for a use case with no volumes; otherwise it turns plain English into an `EstimateRequest`, calls the MCP tools, and explains the breakdown and cheaper variants. It never does arithmetic. It runs locally (`adk web` or `adk run`), starting the server over stdio or using the one from `make serve`; deploying it to Agent Engine is optional.

## What runs where

| Place | What runs | Notes |
|---|---|---|
| Laptop (Phase 1) | Python package; MCP over stdio, or the HTTP app on `127.0.0.1` (`make serve`); the ADK agent | No hosting cost, no network at run time. This is how the project runs |
| Cloud Run (optional) | The same HTTP app, for anyone who hosts their own copy | Deploy script only; costs money while it runs. Nothing is hosted for you |
| Agent Engine (optional) | ADK agent calling a hosted MCP endpoint | Deploy script only; costs money while it runs |
| GitHub Actions | CI on every pull request; weekly snapshot refresh that opens a pull request | Uses the `GCP_PRICING_API_KEY` repository secret |

## Out of scope for this phase

- The web page (dropdown form, share link, CSV download). It comes after the first release.
- Other clouds (AWS, Azure) and other AI platforms (the contract keeps a `provider` field for later). Partner and open models that Vertex AI serves per token are in scope.
- Self-hosted models on GPUs or TPUs, quantization, and the evaluation, tuning and pipelines lifecycle (tasks T39 to T42).
- Negotiated prices, committed use discounts, provisioned throughput.
- A public hosted endpoint.

## Repository layout

```
ai-cost-compass/
  CLAUDE.md                  rules for coding sessions
  PROMPT.md                  the single build prompt
  TASKS.md                   numbered tasks with status
  README.md
  LICENSE
  Makefile
  pyproject.toml
  docs/
    ARCHITECTURE.md
    CONTRACT.md
    COST_MODEL.md
    BUILD_REPORT.md          written by the last task
    USER_GUIDE.md
    CLIENTS.md
  schema/
    *.schema.json            estimate, compare, compare-models, quick-estimate
  examples/
    support_chatbot.json
    mcp_http_client.py
  rates/
    gcp/
      gemini.yaml
      partner_models.yaml
      grounding.yaml
      knowledge.yaml
      bigquery.yaml
      compute.yaml
      network.yaml
      operations.yaml
      catalog_services.yaml
    PRICE_CHANGELOG.md
  scripts/
    build_snapshot.py
    refresh_rates.py           build time only, needs GCP_PRICING_API_KEY
    verify_rates.py
    diff_snapshot.py
    export_schema.py
  src/ai_cost_compass/
    __init__.py
    request.py
    result.py
    options.py
    resolve.py
    cli.py
    server.py
    http_app.py
    model_tiers.py
    providers/
      __init__.py            provider registry
      gcp/
        __init__.py
        options.yaml
        rate_map.yaml
        templates/
          support_chatbot.yaml
          workflow_operator.yaml
          research_analyst.yaml
          multi_agent_orchestrator.yaml
          batch_extraction.yaml
          ...                ten templates in all
        blocks/
          ai_models.py
          knowledge.py
          data.py
          compute.py
          network_ops.py
    pricing/
      models.py              RateRecord, Snapshot
      catalog.py             build time only
      refresh.py             build time only
      build.py
      store.py
    engine/
      price.py
      extras.py
      estimate.py
      drivers.py
      compare.py
      compare_models.py
      quick.py
      assumptions.py
      listing.py
      catalog_search.py
      sources.py
    data/
      snapshot.json
  tests/
    fixtures/
      test_snapshot.json     TEST ONLY fake rates
    unit/
    golden/
    integration/
  agent/
    cost_architect/
    eval/
  deploy/
    cloud_run/
    agent_engine/
  Dockerfile
  .github/workflows/
    ci.yml
    refresh-prices.yml
    release.yml
```
