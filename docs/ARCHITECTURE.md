# Architecture

ai-cost-compass answers one question before anyone builds: what will this AI agent, and the data platform around it, cost per month? It answers with a low, likely and high range, broken down into five blocks, with every line traced to a rate, a source page and the date the rate was checked.

The first provider is Google Cloud. Names and module boundaries stay cloud-generic so a second provider can be added later without changing the contract.

## One engine, three ways in

```
                 +--------------------------------------------+
  MCP client --> |  MCP server (stdio or stateless HTTP)       |
  (Claude Code,  |     tools: estimate, compare, list_options, |
   Gemini CLI)   |            search_catalog, pricing_sources  |
                 +----------------------+---------------------+
                                        |
  ADK agent  ---(MCP over HTTP/stdio)---+
  (Agent Engine)                        |
                                        v
                 +--------------------------------------------+
  Web page   --> |  HTTP routes: POST /estimate, GET /options, |   (web page is a later phase)
  (later)        |               GET /catalog                  |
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

Every door builds the same `EstimateRequest` JSON and gets the same `EstimateResult` back, so the numbers never drift between doors.

## Components

### 1. Contract (`src/ai_cost_compass/request.py`, `result.py`, `options.py`)

Pydantic v2 models for the request, the options file and the result. The JSON Schemas in `schema/` are exported from these models and checked for drift in CI. Details: `docs/CONTRACT.md`.

### 2. Provider data (`src/ai_cost_compass/providers/gcp/`)

- `options.yaml`: the workload row, the five blocks, their dropdowns, allowed values, defaults, the quantities each dropdown value sets (low, likely, high, unit, cost direction), and each block's advanced items.
- `templates/*.yaml`: workload templates (support chatbot, workflow operator, research analyst, multi-agent orchestrator, batch extraction, document Q&A, coding assistant, text to SQL, voice agent, content generation).
- `rate_map.yaml`: which rate ids price each billable item.

### 3. Rates and snapshot (`rates/gcp/`, `src/ai_cost_compass/pricing/`, `scripts/`)

- Curated rate YAML files, one row per price, filled and verified by hand.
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
5. **Compare**: variants are partial requests merged over a base, priced and ranked.

Details: `docs/COST_MODEL.md`.

### 5. MCP server (`src/ai_cost_compass/server.py`, `http_app.py`)

One codebase, two transports: stdio for laptops and stateless streamable HTTP for Cloud Run, using the MCP Python SDK release that supports protocol revision 2026-07-28 (no protocol sessions, no initialize handshake, `server/discover` supported). The HTTP app also serves plain `POST /estimate`, `GET /options` and `GET /catalog` routes for the later web page.

### 6. ADK agent (`agent/cost_architect/`)

A Gemini agent built with google-adk. It turns plain English into an `EstimateRequest`, calls the MCP tools, and explains the breakdown and cheaper variants. It never does arithmetic. It connects over stdio locally and over streamable HTTP when deployed to Agent Engine.

## What runs where

| Place | What runs | Notes |
|---|---|---|
| Laptop | Python package, MCP over stdio | No hosting cost, no network at run time |
| Cloud Run (one service) | Engine, MCP streamable HTTP, `/estimate`, `/options`, `/catalog` | Stateless, scales to zero. Deploy script only; deploying is a human step |
| Agent Engine | ADK agent calling the Cloud Run MCP endpoint | Deploy script only; deploying is a human step |
| GitHub Actions | CI on every pull request; weekly snapshot refresh that opens a pull request | Uses the `GCP_PRICING_API_KEY` repository secret |

## Out of scope for this phase

- The web page (dropdown form, share link, CSV download). It comes after the first release.
- Other clouds and other model providers (the contract keeps a `provider` field for later).
- Negotiated prices, committed use discounts, provisioned throughput.
- A public hosted endpoint.

## Repository layout (target)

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
  schema/
    estimate-request.schema.json
    estimate-result.schema.json
  examples/
    support_chatbot.json
  rates/
    gcp/
      gemini.yaml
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
    verify_rates.py
  src/ai_cost_compass/
    __init__.py
    request.py
    result.py
    options.py
    resolve.py
    cli.py
    server.py
    http_app.py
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
        blocks/
          ai_models.py
          knowledge.py
          data.py
          compute.py
          network_ops.py
    pricing/
      models.py              RateRecord, Snapshot
      catalog.py             build time only
      build.py
      store.py
    engine/
      price.py
      extras.py
      estimate.py
      drivers.py
      compare.py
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
