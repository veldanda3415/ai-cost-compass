# ai-cost-compass task list

Everything needed for the first release except the web page. Work top to bottom: each task lists what it depends on. A task is done only when every "Done when" check passes.

Read first: `CLAUDE.md` (rules), `docs/ARCHITECTURE.md`, `docs/CONTRACT.md`, `docs/COST_MODEL.md`.

## How to use this file

- **Assign**: put a name in the Owner column (`claude-code`, `ravi`, or anyone else).
- **Track**: Status is one of `todo`, `in progress`, `done`, `blocked`. Whoever works a task updates its row and, for `blocked`, writes the reason in Notes.
- **Check**: run the task's "Done when" commands. The final task (T30) runs all of them again from a fresh clone.
- Tasks marked **H** are human steps. The code editor must not do them.

## Status

| # | Task | Phase | Depends on | Owner | Status | Notes |
|---|---|---|---|---|---|---|
| T01 | Repo scaffold and tooling | Setup | none | claude-code | done | uv sync, ruff, pytest OK; Python 3.12 pinned in .python-version |
| T02 | CI workflow | Setup | T01 | claude-code | done | workflow YAML parses; matrix 3.11 and 3.12 runs on the PR |
| T03 | Request models | Contract | T01 | claude-code | done | request models; quantities are JSON numbers |
| T04 | Options file and templates | Contract | T03 | claude-code | done | options.yaml and 5 templates; preset numbers marked TODO tune (H3) |
| T05 | Resolver | Contract | T03, T04 | claude-code | done | resolver layers template, preset, advanced, extras |
| T06 | Result models, schema export, example | Contract | T03, T05 | claude-code | done | 4 JSON Schemas in schema/, drift check clean |
| T07 | Rate records, curated placeholders, rate map | Rates | T03, T04 | claude-code | done | 141 placeholder rates, all price_usd null with TODO (H1) |
| T08 | Billing Catalog client and allow-list | Rates | T07 | claude-code | done | tested on recorded API responses; live API not called (H4) |
| T09 | Snapshot builder, store, verify script | Rates | T07, T08 | claude-code | done | strict build fails with 158 gaps as expected; offline allow-unpriced snapshot committed |
| T10 | Weekly price refresh workflow | Rates | T02, T09 | claude-code | done | workflow YAML parses; not run on GitHub (needs H4 secret) |
| T11 | Pricing core: free tiers, tiers, units | Engine | T09 | claude-code | done | free tiers, tiers, units in Decimal |
| T12 | Block: AI models | Engine | T05, T11 | claude-code | done | tested on TEST ONLY fixture rates |
| T13 | Block: knowledge and RAG | Engine | T05, T11 | claude-code | done | tested on TEST ONLY fixture rates |
| T14 | Block: data and analytics | Engine | T05, T11 | claude-code | done | tested on TEST ONLY fixture rates |
| T15 | Block: compute and runtime | Engine | T05, T11 | claude-code | done | tested on TEST ONLY fixture rates |
| T16 | Block: networking and operations, overhead line | Engine | T05, T11 | claude-code | done | overhead line replaces preset LB and egress at defaults |
| T17 | Added services and catalog search | Engine | T09, T11 | claude-code | done | catalog empty in bundled snapshot until H4; extras then show as unpriced |
| T18 | estimate(): three runs, summary, warnings, echo | Engine | T06, T12 to T17 | claude-code | done | three full runs; warnings; echo |
| T19 | Drivers | Engine | T18 | claude-code | done | unpriced drivers reported with monthly_swing null |
| T20 | Compare | Engine | T18 | claude-code | done | 1 to 6 variants, ranked by likely |
| T21 | Golden tests, no-network test, CLI | Engine | T18 to T20 | claude-code | done | golden cases are TODO placeholders and skip until H2; no-network test passes |
| T22 | MCP server over stdio | MCP | T18 to T21 | claude-code | done | stdio server; protocol 2026-07-28 checked in auto and pinned modes (mcp 2.3.0) |
| T23 | Stateless streamable HTTP and plain routes | MCP | T22 | claude-code | done | /mcp stateless (json_response); 11 tests; served via uvicorn locally |
| T24 | Container and Cloud Run deploy script | MCP | T23 | claude-code | done | dry-run OK; image built with podman (docker CLI emulation), /healthz and /estimate answered 200, runs as uid 10001 |
| T25 | ADK agent | Agent | T22 | claude-code | done | McpToolset stdio/HTTP+ID token; adk web started locally (no model call made: no credentials) |
| T26 | ADK evaluation cases | Agent | T25 | claude-code | done | 3 cases; loads with ADK loader; custom metrics for request fields and response; adk eval is a human run |
| T27 | Agent Engine deploy script | Agent | T24, T25 | claude-code | done | wraps adk deploy agent_engine (ADK 2.17); dry run tested with sockets disabled |
| T28 | README and contributor docs | Docs | T22 to T27 | claude-code | done | README quick start (uv, uvx --from ., pip) checked locally; CLIENTS.md; CONTRIBUTING.md |
| T29 | Packaging and release workflow | Release | T28 | claude-code | done | uv build OK; wheel installed in fresh venv, sources works; wheel has snapshot, YAML, changelog |
| T30 | Fresh-clone check and build report | Release | all above | claude-code | done | fresh clone: all listed commands pass; docs/BUILD_REPORT.md written |
| T31 | Price sources rule, .env and .env.example | Local release | T30 | claude-code | done | CLAUDE.md rules 1, 3, 4, 10 updated; .env loaded by the build scripts |
| T32 | Catalog matching with unit conversion; refresh writes rate files | Local release | T31 | claude-code | done | refresh_rates.py; offline builds keep the catalog; verify compares converted prices |
| T33 | Fill rates from the Billing Catalog and pricing pages | Local release | T32 | claude-code | done | 119 catalog + 15 page rows; 7 null with reasons; verify: 119 same, 0 differ |
| T34 | Golden cases from Google's worked examples | Local release | T33 | claude-code | done | 2 cases pass; pages without usable examples listed in tests/golden/README.md |
| T35 | Preset basis | Local release | T33 | claude-code | done | values kept; TODO tune markers replaced by a documented basis |
| T36 | Run locally: localhost server, sample client, MIT, docs | Local release | T31 | claude-code | done | make serve + examples/mcp_http_client.py checked in two processes |
| T37 | Partner and open models billed per token (Model Garden MaaS) | Models (now) | T33 | claude-code | done | 41 models in 14 families; tiers worked out from price and version (decided 2026-12-18) |
| T38 | Compare one workload across models | Models (now) | T37 | claude-code | done | compare_models tool, POST /compare-models, CLI compare-models |
| T39 | Self-hosted open models: GPU/TPU serving and break-even | Models (later) | T37 | claude-code | todo | later, decided 2026-12-17 |
| T40 | Quantization and memory sizing | Models (later) | T39 | claude-code | todo | later, with T39 |
| T41 | Lifecycle block: evaluation, tuning, pipelines | Lifecycle (next) | T33 | claude-code | todo | |
| T42 | Savings levers and cost per conversation | Results (next) | T38 | claude-code | todo | |
| T43 | Plain-language assumptions in every result | Results (now) | T37 | claude-code | done | assumptions in estimate, compare and compare_models; CLI prints them |
| T44 | More use-case templates | Use cases (now) | T37, T38 | claude-code | done | 10 templates, all on tier models; every one prices fully and runs through compare_models |
| T45 | Company sizes and bigger data defaults | Consistency (now) | T44 | claude-code | done | small/mid/large in options.yaml; loaded_per_day dropdown; BigQuery templates at 10 TB (decided 2026-12-19) |
| T46 | quick_estimate: one server-written answer for every client | Consistency (now) | T45 | claude-code | done | MCP tool, POST /quick-estimate, CLI quick; template picked by keywords |
| T47 | Phase 1 scope note and clearer savings wording | Consistency (now) | T46 | claude-code | done | scope on every result; "saves $X"; ADK prompt updated |
| T48 | Phase 1 release: docs, changelog, version 0.1.0 | Release | T47 | claude-code | done | docs match T37 to T47; stale rate-file TODO notes removed (no price changed); CHANGELOG 0.1.0; __version__ 0.1.0 |
| H1 | Review the fetched prices | Human | T33 | ravi | todo | prices filled by T33; review the rates/ diff and the 7 null rows |
| H2 | Review the golden cases | Human | T34 | ravi | todo | check the two cases against their pages |
| H3 | Review the preset basis | Human | T35 | ravi | todo | change numbers once real traffic is known |
| H4 | Create Billing Catalog API key and repo secret | Human | T10 | ravi | in progress | key created in your project and working from .env; repo secret for the weekly workflow still to add |
| H5 | Confirm licence, then make the repo public and publish to PyPI | Human | T29 | ravi | todo | licence decided: MIT (T36); going public and PyPI remain |
| H6 | Deploy to Cloud Run and Agent Engine | Human | T24, T27 | ravi | done | dropped: the project runs locally; deploy guides kept as optional |
| H7 | Try it locally: server in one terminal, client in another | Human | T36 | ravi | todo | make serve, then examples/mcp_http_client.py or claude mcp add --transport http |
| H8 | Review the new model, GPU and TPU prices and the throughput sources | Human | T37, T39 | ravi | todo | |

---

## Phase 1: Setup

### T01 · Repo scaffold and tooling

**Goal.** A Python project that installs, lints and tests from a clean clone with one command each.

**Files.** `pyproject.toml`, `Makefile`, `.gitignore`, `.python-version`, `LICENSE`, `src/ai_cost_compass/__init__.py`, `src/ai_cost_compass/py.typed`, `tests/unit/test_smoke.py`.

**Details.**
- `uv` project, Python 3.11 or later, src layout, build backend hatchling. Distribution name `ai-cost-compass`, import package `ai_cost_compass`, `__version__ = "0.1.0.dev0"`.
- Runtime dependencies: `pydantic>=2.9,<3`, `pyyaml`. Optional extras: `mcp` (the MCP SDK and an ASGI server such as `uvicorn`), `agent` (`google-adk`), `build` (`httpx` for the catalog client), `dev` (`pytest`, `pytest-cov`, `ruff`, `pytest-socket`, `jsonschema`). Check PyPI for current versions before pinning: when this file was written the latest were `mcp` 2.3.0 and `google-adk` 2.17.0.
- Ruff: line length 100, rules `E,F,I,B,UP,SIM`, `ruff format`.
- `Makefile` targets: `install`, `lint`, `test`, `schema`, `snapshot`, `check` (lint + test + schema drift).
- `LICENSE`: Apache-2.0 (the design doc's recommendation; Ravi confirms in H5 before anything is public).
- Package data: include `data/*.json`, `providers/**/*.yaml`.

**Done when.**
- `uv sync --all-extras` succeeds.
- `uv run ruff check . && uv run ruff format --check .` passes.
- `uv run pytest` passes (smoke test imports the package and checks `__version__`).

### T02 · CI workflow

**Goal.** Every pull request and push to `main` runs lint, tests and the schema drift check.

**Files.** `.github/workflows/ci.yml`.

**Details.**
- Ubuntu, Python 3.11 and 3.12 matrix, `astral-sh/setup-uv`, cache on.
- Steps: `uv sync --all-extras`, `make lint`, `make test`, `make schema` then `git diff --exit-code schema/` (added once T06 exists; until then the step is skipped by checking the folder exists).
- No secrets used in CI.

**Done when.**
- The workflow file passes `uv run python -c "import yaml,sys;yaml.safe_load(open('.github/workflows/ci.yml'))"`.
- `make check` passes locally.

---

## Phase 2: Contract

### T03 · Request models

**Goal.** Pydantic v2 models for `EstimateRequest`, exactly as `docs/CONTRACT.md` section 1.

**Files.** `src/ai_cost_compass/request.py`, `tests/unit/test_request.py`.

**Details.**
- `Quantity`: accepts a number or `{low, likely, high}`; normalises to a `QuantityRange` with three `Decimal`s; validates non-negative and `low <= likely <= high`.
- `AdvancedItem(item: str, quantity: Quantity, unit: str | None, attributes: dict[str, str] | None)`; attributes carry things like a role's `model`.
- `BlockInput(preset: dict[str, str] = {}, advanced: list[AdvancedItem] = [])`.
- `Blocks` with optional `ai_models`, `knowledge`, `data`, `compute`, `network_ops`.
- `Workload(template, conversations_per_day, turns_per_conversation, days_per_month=30)`.
- `ExtraService(catalog_service, sku_id | None, quantity, unit)`.
- `EstimateRequest(schema_version="1.0", provider="gcp", as_of: date | None, region: str | None, currency="USD", workload, blocks=Blocks(), extras=[])`. Only `workload` required. Reject `currency != "USD"` and unknown schema major versions.
- Validation of dropdown values and item ids happens in the resolver (T05), not here, because allowed values depend on the provider's options file.
- `model_config = ConfigDict(extra="forbid")` on every model.

**Done when.**
- `uv run pytest tests/unit/test_request.py` passes, covering: the example file validates; a plain number becomes equal low/likely/high; `low > high` fails; negative fails; an unknown top-level field fails; only `workload` is required.

### T04 · Options file and templates

**Goal.** The provider data that drives presets, `list_options`, the agent and the later web page.

**Files.** `src/ai_cost_compass/options.py`, `src/ai_cost_compass/providers/__init__.py`, `src/ai_cost_compass/providers/gcp/__init__.py`, `src/ai_cost_compass/providers/gcp/options.yaml`, `src/ai_cost_compass/providers/gcp/templates/{support_chatbot,workflow_operator,research_analyst,multi_agent_orchestrator,batch_extraction}.yaml`, `tests/unit/test_options.py`.

**Details.**
- `options.py`: pydantic models for the options file (`Options`, `BlockOptions`, `Dropdown`, `PresetValue`, `QuantitySetting`, `AdvancedItemSpec`, `Template`) and `load_options(provider)`, `load_template(provider, name)`, cached.
- `providers/__init__.py`: a registry mapping provider id to its package path, block calculators (filled in T12 to T16) and rate map. Only `gcp` registered.
- `options.yaml`: every dropdown, value and default in `docs/CONTRACT.md` section 2; every advanced item listed there with `id`, `unit`, `cost_direction`, `description`, and optional `bounds: {min, max}` used for the `quantity_out_of_bounds` warning. Each preset value lists the quantities it sets with `low`, `likely`, `high`, `unit`, `cost_direction`, and a `# TODO tune` comment. Use reasonable placeholder usage numbers (tokens, seconds, GB), never prices.
- The `model` dropdown: store only `default: gemini-flash` and an `aliases` map; the allowed list is read from the snapshot at run time (T09).
- Templates: each sets workload defaults (`conversations_per_day`, `turns_per_conversation`, `region`) and a preset for every block. The first four follow Google's four reference agent architectures; `batch_extraction` sets batch share high and turns per conversation to 1. Add a `description` to each.

**Done when.**
- `uv run pytest tests/unit/test_options.py` passes, covering: the options file loads; every block has every dropdown in the contract table with the right default first; every template loads and every preset value it names exists; every quantity setting has a `cost_direction`; every quantity setting under a preset's `sets` block carries a `TODO tune` comment (simple text check).

### T05 · Resolver

**Goal.** `resolve(request) -> ResolvedRequest`, a flat list of tagged quantity lines.

**Files.** `src/ai_cost_compass/resolve.py`, `tests/unit/test_resolve.py`.

**Details.**
- Order: template defaults, then dropdown presets (request preset over template preset over options default), then advanced items, then extras. Each layer overrides by item id.
- Output `QuantityLine(block, item, unit, low, likely, high, cost_direction, source, attributes)`, with `source` in `template | preset | user`.
- Also return the fully resolved request (every dropdown filled, every quantity explicit) for `echo`, and the resolved workload numbers (`turns_per_month`, `conversations_per_month`, `hours_per_month`).
- Errors: `UnknownOption` for an unknown dropdown or value (message lists allowed values), `UnknownItem` for an unknown advanced item (message suggests close matches with `difflib`).
- `quantity_out_of_bounds` checks happen here and are returned as pending warnings.
- Pure function: no file writes, no globals mutated.

**Done when.**
- `uv run pytest tests/unit/test_resolve.py` passes, covering: the example resolves; every line has a source; advanced beats preset; request preset beats template; an unknown value fails with the allowed list; an unknown item fails with a suggestion; resolving twice gives identical output.

### T06 · Result models, schema export, example

**Goal.** `EstimateResult` models and generated JSON Schemas that CI keeps in sync.

**Files.** `src/ai_cost_compass/result.py`, `scripts/export_schema.py`, `schema/estimate-request.schema.json`, `schema/estimate-result.schema.json`, `tests/unit/test_schema.py`.

**Details.**
- Models exactly as `docs/CONTRACT.md` section 3: `Range` (three Decimals, serialised as strings), `Summary`, `BlockTotal`, `CostLine`, `Driver`, `Warning` (with the codes table as an enum), `EstimateResult`, plus `CompareResult` and `VariantResult` for T20.
- `scripts/export_schema.py` writes both schemas with sorted keys and a trailing newline. `make schema` runs it.
- `examples/support_chatbot.json` already exists; keep it as is.

**Done when.**
- `make schema && git diff --exit-code schema/` shows no diff after a second run.
- `uv run pytest tests/unit/test_schema.py` passes: the example validates against the exported request schema with `jsonschema`.

---

## Phase 3: Rates and snapshot

### T07 · Rate records, curated placeholders, rate map

**Goal.** The rate data model, empty curated rate files for every service the blocks price, and the map from billable items to rate ids.

**Files.** `src/ai_cost_compass/pricing/models.py`, `rates/gcp/{gemini,grounding,knowledge,bigquery,compute,network,operations}.yaml`, `rates/PRICE_CHANGELOG.md`, `src/ai_cost_compass/providers/gcp/rate_map.yaml`, `tests/unit/test_rates_files.py`, `tests/fixtures/test_snapshot.json`.

**Details.**
- `RateRecord` and `Snapshot(snapshot_date, provider, rates: list[RateRecord], catalog: list[RateRecord], gaps: list[str])` with every field in `docs/COST_MODEL.md` section 1.
- Curated files: one placeholder row per rate needed by `docs/COST_MODEL.md` section 3, with `price_usd: null`, `source_url` set to the pricing page the human should check, `verified_on: null`, `notes: "TODO: fill from <page> and verify"`. Cover: Gemini input, cached input, output and cache storage for each model alias, by tier (standard, priority, flex_batch), endpoint (global, regional) and context band; grounding with Google Search, enterprise web and own data; RAG Engine, Vector Search (storage, serving, queries), embeddings, Agent Search; BigQuery on-demand scans, Standard and Enterprise slot-hours, active and long-term storage (logical and physical), streaming and Storage Write API; Cloud Storage classes; Looker Studio Pro seats; Agent Engine vCPU-hours and GiB-hours; Sessions and Memory Bank operations and storage; Cloud Run CPU, memory and requests (request-based and instance-based); GKE Autopilot pod CPU and memory and cluster fee; load balancer rules and data processed; Cloud Armor; HA VPN; Interconnect; Cloud NAT; Cloud DNS; Private Service Connect; egress within region, between regions, to the internet; Cloud Logging, Cloud Trace, Cloud Monitoring; Model Armor.
- Where a Billing Catalog SKU exists for a rate, set `prefer: catalog` and a `catalog_match` (service display name plus description pattern) so the snapshot builder can price it from the SKU and record which.
- `rate_map.yaml`: for every billable item the block calculators emit, the rate id template (for example `gcp.gemini.{model}.{dimension}.{tier}.{endpoint}.{context_band}`).
- `tests/fixtures/test_snapshot.json`: a small snapshot with every rate id the tests need, using obviously fake round prices (1, 2, 5, 10), with `"notes": "TEST ONLY - not a real price"` on each row and `snapshot_date` 2026-01-01. Include one dated change (same id, two rows split at a date) and a few rows with free tiers and tiered prices.

**Done when.**
- `uv run pytest tests/unit/test_rates_files.py` passes: every curated file loads into `RateRecord`; every rate id template in `rate_map.yaml` resolves to at least one curated or catalog-preferred row; every curated row has `source_url`; no curated row has a non-null price without `verified_on` and `verified_by`; every fixture row says TEST ONLY.

### T08 · Billing Catalog client and allow-list

**Goal.** A build-time client for the public Cloud Billing Catalog API that turns SKUs for an allow-list of services into `RateRecord` rows.

**Files.** `src/ai_cost_compass/pricing/catalog.py`, `rates/gcp/catalog_services.yaml`, `tests/unit/test_catalog.py`, `tests/fixtures/catalog/*.json`.

**Details.**
- Read the key from `GCP_PRICING_API_KEY`. Use `httpx`. Endpoints: `services.list` and `services.skus.list` (`https://cloudbilling.googleapis.com/v1/services` and `.../services/{id}/skus`), with paging, `currencyCode=USD`, retry with backoff on 429 and 5xx, and a timeout.
- Allow-list file: the services the blocks price plus Pub/Sub, Cloud Storage, Dataflow, Cloud SQL, AlloyDB, Firestore, Memorystore, Interconnect, Private Service Connect, Secret Manager, Artifact Registry, Cloud Scheduler, Cloud Tasks, Eventarc, Workflows (about 40 in all). Filter SKUs to the regions in the file (default `us-central1`, `global`, `us`, `multi-regions`).
- Map each SKU's `pricingInfo[0].pricingExpression` to `price_usd` (units + nanos), `unit` (`usageUnit`), `unit_size`, and `tiers` from `tieredRates`. Record `sku_id`, `serviceRegions`, `description`, `source_url` (the SKU page in the public pricing docs or the catalog API URL), `verified_on` = build date, `origin: catalog`.
- This module is the only one allowed to import `httpx`. Never import it from the engine or server.

**Done when.**
- `uv run pytest tests/unit/test_catalog.py` passes using recorded fixture responses (mock the HTTP layer with `httpx.MockTransport`): paging works, tiered rates parse, a service not on the allow-list is skipped, a missing key raises a clear error.

### T09 · Snapshot builder, store, verify script

**Goal.** One command builds `src/ai_cost_compass/data/snapshot.json`; the runtime reads it with date-aware lookups.

**Files.** `src/ai_cost_compass/pricing/build.py`, `src/ai_cost_compass/pricing/store.py`, `scripts/build_snapshot.py`, `scripts/verify_rates.py`, `src/ai_cost_compass/data/snapshot.json`, `tests/unit/test_build.py`, `tests/unit/test_store.py`.

**Details.**
- `build_snapshot.py [--offline] [--allow-unpriced] [--out PATH]`: loads curated YAML, fetches catalog rows unless `--offline` or no key, prices `prefer: catalog` rows from their matched SKU, merges, sorts by id, writes JSON with `snapshot_date` and a `gaps` list (curated rows still null). Strict mode (default) fails if any curated row has a null price or lacks `source_url` or `verified_on`. `--allow-unpriced` keeps null rows and lists them in `gaps`.
- Commit a snapshot built with `--offline --allow-unpriced` so the package works out of the box with zero prices and an `unpriced_rates` warning, until H1 is done.
- `store.py`: `load_snapshot(path=None)` (default: bundled file via `importlib.resources`), `get_rate(id, as_of)`, `find_rates(pattern)`, `models()` (Gemini models present, for the `model` dropdown), `upcoming_changes(ids, as_of, days=90)`, `catalog_skus()`. Cache the loaded snapshot.
- `verify_rates.py`: for curated rows that also match a catalog SKU, print id, curated price, catalog price and difference; exit 1 on any mismatch unless `--report-only`.
- `make snapshot` runs `build_snapshot.py --offline --allow-unpriced`.

**Done when.**
- `make snapshot` works from a clean clone with no API key.
- `uv run python scripts/build_snapshot.py --offline` (strict) fails and lists the unpriced rows (expected until H1).
- `uv run pytest tests/unit/test_build.py tests/unit/test_store.py` passes: the dated change in the fixture returns the old rate before the date and the new one on and after it; `RateNotFound` names id and date; `upcoming_changes` finds the change within 90 days and not outside; strict mode fails on a null row.

### T10 · Weekly price refresh workflow

**Goal.** A scheduled job rebuilds the snapshot and opens a pull request with what changed. It never commits to `main`.

**Files.** `.github/workflows/refresh-prices.yml`, `scripts/diff_snapshot.py`, `tests/unit/test_diff_snapshot.py`.

**Details.**
- Weekly cron (Mondays 09:00 UTC) and manual dispatch. Uses the `GCP_PRICING_API_KEY` secret (H4). Runs `build_snapshot.py --allow-unpriced`, `verify_rates.py --report-only`, and `diff_snapshot.py old new` which prints added, removed and changed rates as Markdown.
- Prepends a dated entry to `rates/PRICE_CHANGELOG.md` and opens a pull request with `peter-evans/create-pull-request` on branch `prices/refresh-YYYY-MM-DD`, body = the diff and the verify report. If nothing changed, no pull request.
- `permissions: contents: write, pull-requests: write` only.

**Done when.**
- The workflow YAML parses.
- `uv run pytest tests/unit/test_diff_snapshot.py` passes: added, removed and changed rates are each reported; identical snapshots report no changes.

---

## Phase 4: Engine

All engine code is pure: input objects in, result objects out, no I/O except reading the snapshot through `store.py`. Use `tests/fixtures/test_snapshot.json` in every engine test.

### T11 · Pricing core: free tiers, tiers, units

**Goal.** One function prices a list of billable lines against the snapshot for one run.

**Files.** `src/ai_cost_compass/units.py`, `src/ai_cost_compass/engine/price.py`, `tests/unit/test_units.py`, `tests/unit/test_price.py`.

**Details.**
- `units.py`: named conversions (tokens to millions, GiB to GB, bytes to TiB, seconds to hours, requests to millions) with `Decimal`.
- `BillableLine(block, item, label, rate_id, quantity: Decimal, unit, recurrence, quantity_source, origin)`.
- `price_run(lines, snapshot, as_of) -> list[PricedLine]`: groups lines by rate id, converts units to the rate's unit, applies the monthly free tier once per rate id per run and allocates it across lines in proportion, applies tiered prices across the summed quantity, returns per-line cost with `rate`, `free_tier_used`, `source_url`, `verified_on`, `priced` (false when the rate price is null; cost 0).
- `RateNotFound` propagates with context (which block and item asked for it).

**Done when.**
- `uv run pytest tests/unit/test_units.py tests/unit/test_price.py` passes: a quantity below the free tier costs 0; just above it costs only the excess; the free tier is used once across two lines with the same rate id and split in proportion; a three-tier rate prices across tiers correctly; a null rate gives cost 0 and `priced=false`; everything is `Decimal`.

### T12 · Block: AI models

**Goal.** Turn resolved ai_models quantities into billable lines per `docs/COST_MODEL.md` 3.1.

**Files.** `src/ai_cost_compass/providers/gcp/blocks/ai_models.py`, `tests/unit/blocks/test_ai_models.py`.

**Details.**
- Function signature shared by all blocks: `build_lines(resolved: ResolvedRequest, values: dict[str, Decimal], snapshot) -> list[BillableLine]`, where `values` holds the one value per quantity for the current run (low, likely or high end already chosen by T18).
- Roles, batch share at flex_batch tier, long-context share at the gt_200k band, uncached vs cached input, output including thinking tokens, cache storage.
- Model aliases resolve to snapshot model ids; an unknown model raises `UnknownOption` listing models in the snapshot.
- No silent fallback for tier, endpoint or context band.
- Emit the `long_context` pending warning when the share is above 0.

**Done when.**
- `uv run pytest tests/unit/blocks/test_ai_models.py` passes with hand-computed expectations on the fixture snapshot: cache share 0 vs 0.5; thinking tokens billed as output; 10% long-context turns priced at the gt_200k rate; batch share priced at flex_batch; two roles with different models; a missing regional Priority rate raises.

### T13 · Block: knowledge and RAG

**Goal.** Billable lines per `docs/COST_MODEL.md` 3.2.

**Files.** `src/ai_cost_compass/providers/gcp/blocks/knowledge.py`, `tests/unit/blocks/test_knowledge.py`.

**Details.** Each retrieval backend, the one-time initial embedding line (`recurrence: one_time`), re-embedding per refresh, query embeddings, grounding by type with free allowance (applied by T11 through the rate row).

**Done when.**
- Tests pass for each backend including `none` (no lines); the initial embedding is one-time; grounding below the free allowance costs 0 on the fixture; `bigquery_vector` scan lines live in this block only.

### T14 · Block: data and analytics

**Goal.** Billable lines per `docs/COST_MODEL.md` 3.3.

**Files.** `src/ai_cost_compass/providers/gcp/blocks/data.py`, `tests/unit/blocks/test_data.py`.

**Done when.**
- Tests pass for on-demand with the free scan allowance, Standard and Enterprise slots (baseline plus autoscale), `none`, logical vs physical storage, active vs long-term, Cloud Storage classes, Looker Studio (no line) vs Looker Studio Pro (seat lines).

### T15 · Block: compute and runtime

**Goal.** Billable lines per `docs/COST_MODEL.md` 3.4.

**Files.** `src/ai_cost_compass/providers/gcp/blocks/compute.py`, `tests/unit/blocks/test_compute.py`.

**Done when.**
- Tests pass for Agent Engine (scale to zero vs warm instances, free hours), Sessions and Memory Bank, Cloud Run request-based vs always-allocated, Cloud Run functions billing as Cloud Run, GKE Autopilot with cluster fee, and an extra tool service.

### T16 · Block: networking and operations, overhead line

**Goal.** Billable lines per `docs/COST_MODEL.md` 3.5, including the estimated network overhead.

**Files.** `src/ai_cost_compass/providers/gcp/blocks/network_ops.py`, `tests/unit/blocks/test_network_ops.py`.

**Done when.**
- Tests pass: every advanced network and operations item produces its line; defaults with no advanced items produce the `derived` overhead lines and the `estimated_network_overhead` warning; any advanced item or non-default dropdown removes the overhead line; logging below its free allowance costs 0.

### T17 · Added services and catalog search

**Goal.** Price `extras` from catalog SKUs and let users find SKUs by name.

**Files.** `src/ai_cost_compass/engine/extras.py`, `src/ai_cost_compass/engine/catalog_search.py`, `tests/unit/test_extras.py`, `tests/unit/test_catalog_search.py`.

**Details.**
- `extras.build_lines`: exact `sku_id` match prices directly; otherwise best match by service name and unit, with the `catalog_match_by_name` warning; no match raises with the closest services listed.
- `catalog_search.search(text, limit=10)`: case-insensitive match over service name and SKU description, ranked by token overlap then `difflib` ratio; returns sku_id, service, description, unit, rate, regions, source.

**Done when.**
- Tests pass: exact SKU; name-only match with warning; no match error; search returns the fixture Pub/Sub SKU first for "pub sub" and "Pub/Sub".

### T18 · estimate(): three runs, summary, warnings, echo

**Goal.** The main entry point: `estimate(request) -> EstimateResult`.

**Files.** `src/ai_cost_compass/engine/estimate.py`, `src/ai_cost_compass/engine/sources.py`, `tests/unit/test_estimate.py`, `tests/integration/test_example.py`.

**Details.**
- Resolve (T05); for each of low, likely, high, pick each quantity's value by `cost_direction`, run every block calculator from the provider registry plus extras, price with T11.
- Merge the three runs into `CostLine`s with low/likely/high quantity, free tier used and cost.
- Summary: monthly totals (monthly recurrence only), one-time setup totals, per conversation, per 1,000 conversations, unpriced count, disclaimer, snapshot date, as_of.
- Blocks: the five plus `extras`, each with low/likely/high and share of the likely total (0 when the total is 0).
- Warnings: everything pending from resolve and blocks, plus `rate_changes_soon` (T09 `upcoming_changes`), `unpriced_rates`, `wide_range`.
- Echo: the fully resolved request.
- `sources.py`: `pricing_sources()` returns snapshot date, counts by family and origin, unpriced count, distinct source pages, and the `gaps` list.

**Done when.**
- `uv run pytest tests/unit/test_estimate.py tests/integration/test_example.py` passes: low <= likely <= high for every block and the total on the example; a request with all plain numbers gives low == likely == high; `cache_hit_share` (direction down) at its high value lands in the low run; the free tier is applied per run, not scaled; the bundled (unpriced) snapshot returns a result with `unpriced_lines > 0` and the warning rather than an error; the result validates against `schema/estimate-result.schema.json`.

### T19 · Drivers

**Goal.** The two or three inputs that widen the range most.

**Files.** `src/ai_cost_compass/engine/drivers.py`, `tests/unit/test_drivers.py`.

**Details.** Per `docs/COST_MODEL.md` section 6. Only quantities with a spread. Skip lines whose rate is unpriced from the swing calculation but still report them if the swing is unknown (note "unpriced"). Wire into `estimate()` (`drivers`, `biggest_line`).

**Done when.**
- Tests pass: on the fixture, a request where only input tokens have a spread reports that item first; a request with no spreads reports no drivers; results are deterministic.

### T20 · Compare

**Goal.** `compare(request, variants) -> CompareResult`.

**Files.** `src/ai_cost_compass/engine/compare.py`, `tests/unit/test_compare.py`.

**Details.** Deep merge (dicts merge, lists replace); 1 to 6 variants; names unique; rank by likely total ascending; deltas for low/likely/high vs base; changed lines with before and after likely cost.

**Done when.**
- Tests pass: Flash vs Pro, caching none vs heavy, Agent Engine vs Cloud Run, on-demand vs Standard slots each produce a variant with the expected sign of delta on the fixture; a variant equal to the base has zero delta and no changed lines; ranking is stable.

### T21 · Golden tests, no-network test, CLI

**Goal.** Placeholders for Google's worked examples, proof of no runtime network, and a command line for quick checks.

**Files.** `tests/golden/README.md`, `tests/golden/cases/TODO_gemini_example.yaml`, `tests/golden/cases/TODO_agent_engine_example.yaml`, `tests/golden/test_golden.py`, `tests/unit/test_no_network.py`, `src/ai_cost_compass/cli.py`, `tests/unit/test_cli.py`.

**Details.**
- Golden case format: `name`, `source_url`, `verified_on`, `request` (EstimateRequest), `expected_monthly_likely` (string, to the cent), optional `expected_lines`. The test runs each case against the bundled snapshot. Cases whose file name starts with `TODO_` or whose rates are unpriced are skipped with a clear reason. H2 fills them.
- No-network test: with `pytest-socket` disabling sockets, import the package, load the snapshot, run `estimate`, `compare`, `search_catalog`, `pricing_sources`.
- CLI (`ai-cost-compass` console script): `estimate FILE [--json]`, `compare FILE --variant name=path.json ...`, `options`, `search TEXT`, `sources`. Human output is a compact table; `--json` prints the result model.

**Done when.**
- `uv run pytest tests/golden tests/unit/test_no_network.py tests/unit/test_cli.py` passes (golden cases skipped with a reason).
- `uv run ai-cost-compass estimate examples/support_chatbot.json` prints a per-block table and the unpriced warning.

---

## Phase 5: MCP server

### T22 · MCP server over stdio

**Goal.** The five tools from `docs/CONTRACT.md` section 4 over stdio.

**Files.** `src/ai_cost_compass/server.py`, `tests/integration/test_mcp_stdio.py`.

**Details.**
- Before writing code, check the installed MCP Python SDK version and its docs for the server API, structured output, and support for protocol revision 2026-07-28 (stateless: no protocol sessions, no initialize handshake, `server/discover`). Pin the version range in `pyproject.toml` and note the version in `docs/BUILD_REPORT.md`.
- Tools in fixed order: `estimate`, `compare`, `list_options`, `search_catalog`, `pricing_sources`. Input schemas come from the pydantic models. Return structured content plus a short text summary (monthly range, biggest block, unpriced count).
- Tool descriptions say: list prices as of the snapshot date, no negotiated discounts; the AI must not do arithmetic on top.
- Validation errors return a tool error with the message from the resolver (allowed values, suggestions), not a stack trace.
- Console script `ai-cost-compass-mcp` runs stdio.
- Add resources: each template as a readable resource, and the price changelog.

**Done when.**
- `uv run pytest tests/integration/test_mcp_stdio.py` passes: spawn the server over stdio with the SDK client, discover tools in the fixed order, call each tool, get structured results that validate against the result models; a bad dropdown value returns a tool error naming the allowed values.

### T23 · Stateless streamable HTTP and plain routes

**Goal.** The same server over stateless streamable HTTP, plus plain JSON routes, in one ASGI app.

**Files.** `src/ai_cost_compass/http_app.py`, `tests/integration/test_http.py`.

**Details.**
- Mount the MCP streamable HTTP endpoint at `/mcp` in stateless mode. Add `POST /estimate`, `POST /compare`, `GET /options`, `GET /catalog`, `GET /healthz` per `docs/CONTRACT.md` section 5. Validation errors return 422 with the resolver message.
- Console script `ai-cost-compass-http` runs uvicorn on `0.0.0.0:$PORT` (default 8080).
- No module-level mutable state besides the read-only snapshot cache.

**Done when.**
- `uv run pytest tests/integration/test_http.py` passes: each route works through an ASGI test client; two `estimate` calls through `/mcp` without any session header both succeed, the second does not depend on the first, and they return identical results for identical input; two app instances answer interleaved calls identically.

### T24 · Container and Cloud Run deploy script

**Goal.** A container image and a deploy script for Cloud Run. Nothing is deployed.

**Files.** `Dockerfile`, `.dockerignore`, `deploy/cloud_run/deploy.sh`, `deploy/cloud_run/README.md`, `tests/unit/test_deploy_files.py`.

**Details.**
- Multi-stage build on `python:3.12-slim` with `uv`, non-root user, `CMD ai-cost-compass-http`, listens on `$PORT`.
- `deploy.sh` takes `PROJECT_ID`, `REGION` (default `us-central1`), `SERVICE` (default `ai-cost-compass`) from env, uses `gcloud run deploy --source .` with `--no-allow-unauthenticated`, min instances 0, and prints the URL. It starts with `set -euo pipefail` and refuses to run if `PROJECT_ID` is unset. Add `--dry-run` that only prints the commands.
- README: how to deploy, how to call it with an identity token, the cost of leaving it running (scales to zero).

**Done when.**
- `bash -n deploy/cloud_run/deploy.sh` passes and `PROJECT_ID=x bash deploy/cloud_run/deploy.sh --dry-run` prints commands without running gcloud.
- If Docker is available: `docker build -t ai-cost-compass .` succeeds and `docker run -p 8080:8080 ai-cost-compass` answers `GET /healthz`. If Docker is not available, record that in Notes and in the build report.

---

## Phase 6: ADK agent

### T25 · ADK agent

**Goal.** `agent/cost_architect`, an ADK agent that turns plain English into a request and explains the result using the MCP tools.

**Files.** `agent/cost_architect/__init__.py`, `agent/cost_architect/agent.py`, `agent/cost_architect/prompts.py`, `agent/cost_architect/.env.example`, `agent/README.md`, `tests/unit/test_agent_config.py`.

**Details.**
- Check the installed `google-adk` docs for the current MCP toolset class and the stdio and streamable HTTP connection parameter classes before writing code.
- Model from env `COMPASS_AGENT_MODEL` (default a current Gemini Flash model id). Connection: stdio to `ai-cost-compass-mcp` by default; streamable HTTP when `COMPASS_MCP_URL` is set (for Agent Engine), with an identity token header when `COMPASS_MCP_AUDIENCE` is set.
- Instruction (in `prompts.py`): call `list_options` first; pick the closest template; set the five blocks' dropdowns from what the user said and leave the rest at defaults; ask at most two questions, only when traffic or the model is unknown; call `estimate`, then `compare` with two or three cheaper variants (Flash-Lite, more caching, Cloud Run instead of Agent Engine, BigQuery editions instead of on-demand); reply with the monthly low, likely and high, the biggest block, the top savings with amounts, and the assumptions made; never do arithmetic; always say the figures are list prices as of the snapshot date; if `unpriced_lines > 0`, say plainly that some rates are not yet filled in.
- `.env.example` with placeholder names only, no values.

**Done when.**
- `uv run pytest tests/unit/test_agent_config.py` passes: the agent module imports, has the MCP toolset configured for stdio by default and HTTP when `COMPASS_MCP_URL` is set, and the instruction contains the no-arithmetic and list-price rules.
- `uv run adk web agent` starts locally (manual check by a human with a Gemini API key or Vertex credentials; the editor records whether it could start it).

### T26 · ADK evaluation cases

**Goal.** Evaluation cases that check the agent calls the right tools with sensible requests.

**Files.** `agent/eval/*.test.json` (or the current ADK eval format), `agent/eval/test_config.json`, `agent/eval/README.md`.

**Details.** Three cases: a support bot for 2,000 users a day that also queries BigQuery; a research analyst with a 1 TB corpus; a user who asks for the cheapest design. Each checks the tool trajectory (`list_options`, then `estimate`, then `compare`) and key request fields (template, conversations_per_day, retrieval, bigquery_pricing). Response checks stay loose (mentions low, likely, high and "list prices").

**Done when.**
- The eval files load with the ADK eval loader in a unit test (no model call).
- `agent/eval/README.md` gives the command to run them (`adk eval ...`), which needs model credentials and is a human run.

### T27 · Agent Engine deploy script

**Goal.** A script that deploys the agent to Agent Engine, pointing at the Cloud Run MCP endpoint. Nothing is deployed.

**Files.** `deploy/agent_engine/deploy.py`, `deploy/agent_engine/README.md`, `tests/unit/test_agent_engine_deploy.py`.

**Details.**
- Check the current Vertex AI SDK / ADK docs for deploying an ADK agent to Agent Engine. Read `PROJECT_ID`, `REGION`, `STAGING_BUCKET`, `COMPASS_MCP_URL` from env; refuse to run if any is missing; `--dry-run` prints the config and exits.
- README: prerequisites (Cloud Run service deployed and its URL, service account that can invoke it), the deploy command, how to query the deployed agent, how to delete it to stop charges.

**Done when.**
- `uv run python deploy/agent_engine/deploy.py --dry-run` with the four env vars set prints the config and makes no network call (test with sockets disabled).

---

## Phase 7: Docs and release

### T28 · README and contributor docs

**Goal.** Someone with a fresh clone can install and get a first estimate from the README alone.

**Files.** `README.md`, `CONTRIBUTING.md`, `docs/CLIENTS.md`.

**Details.**
- README: one-line pitch; status (prices still being verified until H1 is done); quick start (`uvx` and `pip`); first estimate with the CLI; MCP client configs for Claude Code (`claude mcp add`), Claude Desktop (JSON), and Gemini CLI (`settings.json`); the example request and a sample of the output; how ranges work (three runs, drivers, plausible bounds); the five blocks and the advanced items; the list-price disclaimer (list prices only, no negotiated discounts or committed use, as of the snapshot date, not an official Google tool); how to report a wrong rate; roadmap (web page, other clouds and model providers, provisioned throughput, committed use).
- CONTRIBUTING: how to add or fix a rate (source page, verified_on, verified_by, PR), how to add a template, how to add a provider (folder layout and registry), running checks.
- `docs/CLIENTS.md`: the full client configs.
- Keep the existing "Building with Claude Code" section of the README.

**Done when.**
- Every command in the README quick start runs successfully from a fresh clone (T30 checks this).
- No section mentions building a UI in this phase.

### T29 · Packaging and release workflow

**Goal.** A clean wheel and sdist, and a release workflow that a human triggers.

**Files.** `.github/workflows/release.yml`, `CHANGELOG.md`, `pyproject.toml` (metadata).

**Details.**
- Metadata: description, readme, license, classifiers, project URLs, keywords.
- `release.yml`: on a `v*` tag, build with `uv build`, run checks, attach artifacts to a GitHub release, and publish to PyPI with trusted publishing **only** if the `pypi` environment exists (H5 sets it up). Never runs on push to `main`.
- `CHANGELOG.md` with an unreleased section listing what this build adds.

**Done when.**
- `uv build` produces a wheel and sdist; installing the wheel in a fresh venv and running `ai-cost-compass sources` works; the wheel contains `data/snapshot.json` and the provider YAML files.

### T30 · Fresh-clone check and build report

**Goal.** Prove the whole thing works from a clean clone and hand Ravi a clear list of what is left.

**Files.** `docs/BUILD_REPORT.md`, `TASKS.md` (status table).

**Details.**
- In a temporary directory, clone the repo (or copy the working tree without `.venv`), then run: `uv sync --all-extras`, `make check`, `make snapshot`, `uv run ai-cost-compass estimate examples/support_chatbot.json`, `uv run ai-cost-compass search "pub sub"`, the stdio MCP test, the HTTP test, the deploy dry runs.
- `docs/BUILD_REPORT.md`: date; versions pinned (Python, MCP SDK, google-adk); each task with done or blocked and why; test counts; what could not be checked here (Docker, `adk web`, evals with a model); and the human steps H1 to H7 with exactly what each needs.
- Update every row in the status table.

**Done when.**
- All commands above succeed (or are recorded as not possible in this environment with the reason).
- `docs/BUILD_REPORT.md` exists and every T row in the status table is `done` or `blocked` with a note.

---

## Phase 8: Local release

Decided on 2026-12-17: prices are fetched rather than typed in, the project runs locally (nothing hosted), the licence is MIT, and MCP is tried with a server in one terminal and a client in another.

### T31 · Price sources rule, .env and .env.example

**Goal.** Let prices come from the Billing Catalog API or the pricing page, and keep the API key in a local file.

**Files.** `CLAUDE.md`, `CONTRIBUTING.md`, `.env.example`, `agent/cost_architect/.env.example`, `src/ai_cost_compass/envfile.py`.

**Details.**
- Rule 1: a price comes from the catalog (`prefer: catalog`, `verified_by: cloud-billing-catalog`) or the pricing page (that page as `source_url`, date and reader stamped); a price neither publishes stays `null` with a note saying why; a human reviews every price change.
- `.env.example` lists `GCP_PRICING_API_KEY` with no value; `envfile.load_env_file` sets keys not already in the environment.

**Done when.** `test_root_env_example_has_names_only` and `test_env_file_sets_only_missing_keys` pass; `.env` is git-ignored.

### T32 · Catalog matching with unit conversion; refresh writes rate files

**Goal.** Price curated rows from SKUs whose unit differs from the row's, and keep the price in the rate file.

**Files.** `pricing/models.py`, `pricing/build.py`, `pricing/refresh.py`, `scripts/refresh_rates.py`, `scripts/build_snapshot.py`, `scripts/verify_rates.py`, `.github/workflows/refresh-prices.yml`, `Makefile`.

**Details.**
- `catalog_match` takes the SKU's `unit` and `per_unit` (SKU units per row unit); a zero-priced first tier becomes the row's free tier.
- `refresh_rates.py` rewrites price, tiers, free tier, `sku_id` and stamp of rows whose SKU changed; unchanged rows keep their stamp.
- An offline `build_snapshot.py` carries the existing catalog section over and does not reprice.
- `make refresh` and `make serve`.

**Done when.** `tests/unit/test_refresh.py` and `test_offline_build_carries_the_catalog_over` pass; the workflow YAML parses.

### T33 · Fill rates from the Billing Catalog and pricing pages

**Goal.** Real list prices for every curated row Google publishes.

**Files.** `rates/gcp/*.yaml`, `rates/PRICE_CHANGELOG.md`, `src/ai_cost_compass/data/snapshot.json`.

**Done when.** `verify_rates.py` reports 0 differences; the only gaps are rows whose notes say Google publishes no price; the example estimate has no unpriced lines.

### T34 · Golden cases from Google's worked examples

**Goal.** Check the engine against Google's own arithmetic where the pages have usable examples.

**Files.** `tests/golden/`.

**Done when.** Every case passes to the cent and `tests/golden/README.md` lists each page checked and why its examples were used or not.

### T35 · Preset basis

**Goal.** Replace the `# TODO tune` markers with a stated basis for the usage numbers.

**Files.** `providers/gcp/options.yaml`, `providers/gcp/templates/*.yaml`, `docs/CONTRACT.md`, `tests/unit/test_options.py`.

**Done when.** No `TODO` remains in the options or templates and every template estimates with no unpriced lines.

### T36 · Run locally: localhost server, sample client, MIT, docs

**Goal.** Make the two-terminal setup the documented way to try MCP.

**Files.** `src/ai_cost_compass/http_app.py`, `Dockerfile`, `examples/mcp_http_client.py`, `README.md`, `docs/CLIENTS.md`, `agent/README.md`, `deploy/*/README.md`, `LICENSE`, `pyproject.toml`.

**Details.** The HTTP server binds to `127.0.0.1` unless `HOST` is set (the image sets `0.0.0.0`); deploy guides are marked optional; licence MIT.

**Done when.** With `make serve` in one process, `examples/mcp_http_client.py` in another lists the five tools and returns an estimate; the wheel metadata says MIT.

## Phase 9: More models and the model lifecycle

Decided on 2026-12-17: price more than Gemini. Model Garden bills models in three ways, and each needs different work:
1. Google's own models per token (Gemini, embeddings): done.
2. Partner and open models that Google serves per token (MaaS): same shape as Gemini, so mostly new rate rows (T37).
3. Open-weight models you deploy yourself: billed per machine-hour whatever the token count, so the engine needs new logic (T39, T40).

**This round ("now")**: T37, T38, T43 and T44. **Next**: T41 and T42. **Later**: T39 and T40 (self-hosting).

**Model tiers.** Every estimate considers the latest high, medium and low model from each provider (for example Gemini Pro / Flash / Flash-Lite, Claude Opus / Sonnet / Haiku, and the largest, middle and smallest current model of each open-model family Google serves). The tier map lives in `options.yaml`; a human decides which model is "latest" when the refresh reports a new one.

Rule 1 applies to every new row. Throughput figures (tokens per second per replica) and benchmark scores are not prices, but they get the same care: a source URL and date, or a value the user supplies. The engine never judges model quality: a comparison says it ranks cost only and that quality needs the user's own eval.

### T37 · Partner and open models billed per token (Model Garden MaaS)

**Goal.** Let the `ai_models` block price the per-token models Vertex AI serves besides Gemini: Anthropic Claude, Meta Llama, Mistral, DeepSeek, Qwen and other MaaS models on the pricing page.

**Files.** `rates/gcp/partner_models.yaml` (new), `src/ai_cost_compass/pricing/catalog.py` allow-list, `src/ai_cost_compass/providers/gcp/options.yaml`, `src/ai_cost_compass/providers/gcp/blocks/ai_models.py`, `docs/COST_MODEL.md`, `src/ai_cost_compass/data/snapshot.json`, `rates/PRICE_CHANGELOG.md`, tests.

**Details.**
- Gemini too: today only the 2.5 family is priced. Add the newest Gemini models in the catalog so the Google tiers are current.
- One row for each model × dimension (`input`, `output`, `cached_input`, `cache_write` where the model has it) × tier (`standard`, `flex_batch` where offered) × endpoint (`global` or region, as the page lists). `context_band: none` unless the model's price changes with context length.
- Prefer `catalog_match`; use the pricing page only for models the Billing Catalog lacks. Models priced by a Marketplace subscription and not per token are listed in the notes and left out.
- Rename the block's `gemini.*` input ids to model-generic ids (`model.*`), keeping the old ids as aliases so saved requests still resolve (rule 7).
- A model without a cache or batch price: if the request asks for caching or batch on it, the engine prices those turns at the normal rate and adds a warning. It never borrows another model's rate.
- Add `cache_write` (Claude bills writing to the cache) as a new dimension with a share input defaulting to 0.
- Aliases: `claude-sonnet`, `claude-haiku`, `llama`, and so on, each pointing to a model id in the snapshot.
- A `model_tiers` map in `options.yaml`: provider → `high` / `medium` / `low` → model id, for the latest models of each provider. A request may name a model as `<provider>:<tier>` (for example `anthropic:medium`).
- `refresh_rates.py` lists catalog model SKUs whose model is not in any rate row, so a newer model is noticed; updating the tier map stays a human step (H8).

**Done when.**
- `make refresh` then `verify_rates.py` report 0 differences for the new rows.
- Every provider in `model_tiers` has a priced model for each tier it offers, and `anthropic:medium` resolves.
- `uv run ai-cost-compass estimate` succeeds with `model` set to at least one Claude, one Llama and one other MaaS model.
- A unit test on TEST ONLY fixture rates covers a cache-write share, and a missing batch rate producing a warning rather than another model's rate.
- `make check` passes.

### T38 · Compare one workload across models

**Goal.** Answer "what would this agent cost on model A, B or C?" in one call.

**Files.** `request.py`, `result.py`, `engine/compare.py`, `mcp_server.py`, `http_app.py`, CLI, `schema/`, `docs/CONTRACT.md`, `examples/compare_models.json`.

**Details.**
- `CompareModelsRequest`: one estimate request plus a model list. With no list, it uses the `model_tiers` map: high, medium and low of each provider (the 6-variant limit does not apply to this default set). Build one variant per model from the existing `compare` code; do not write a second engine path.
- Each result row: monthly low/likely/high, cost per turn and per conversation, and the change against the first model.
- The result carries `quality_assessed: false` and a note to check quality with the user's own eval set.
- An MCP tool `compare_models` and an HTTP route `POST /compare-models` that both use these models (rule 9).

**Done when.** The example with no model list returns a ranked row for every provider and tier in `model_tiers`; the schema drift check is clean; the MCP tool list includes `compare_models`; `make check` passes.

### T39 · Self-hosted open models: GPU/TPU serving and break-even

**Goal.** Price an open-weight model the user deploys themselves (for example Gemma, Llama, Qwen) on a Vertex AI endpoint, on GKE, or on Cloud Run with GPUs, and show the monthly volume at which this costs less than a per-token model.

**Files.** `rates/gcp/accelerators.yaml` (new), `src/ai_cost_compass/providers/gcp/blocks/self_hosted.py` (new), `options.yaml`, `request.py`, `docs/COST_MODEL.md`, tests.

**Details.**
- Rates: machine and accelerator hours for L4, A100 80GB, H100 and TPU v5e or v6e, for Vertex AI prediction nodes, Compute Engine/GKE (on-demand and spot), and Cloud Run GPU seconds. All prices from the catalog or the page.
- Inputs:
  - serving platform
  - machine shape
  - tokens per second per replica (low/likely/high; the user supplies it, or a sourced default labelled as an assumption)
  - peak-to-average ratio
  - minimum replicas, and whether it scales to zero
  - hours up per month
- Arithmetic: `replicas = max(min_replicas, ceil(peak tokens/s ÷ throughput per replica))`; monthly cost = replica-hours × hourly rate.
- Break-even: the monthly token volume at which the self-hosted cost equals a chosen per-token model, reported as a number plus the points a client needs to draw the two cost lines.

**Done when.**
- Unit tests on TEST ONLY rates check replica count, scale-to-zero and break-even to the cent.
- An example request for Gemma on L4 estimates with no unpriced lines.
- `make check` passes.

### T40 · Quantization and memory sizing

**Goal.** Show how precision (FP16, FP8/INT8, INT4) changes the hardware a self-hosted model needs, and so its cost.

**Files.** `src/ai_cost_compass/providers/gcp/blocks/self_hosted.py`, `src/ai_cost_compass/providers/gcp/options.yaml` (accelerator memory per machine shape, citing Google's machine-type pages), `docs/COST_MODEL.md`, tests.

**Details.**
- Memory needed = parameters × bytes per parameter (FP16 2, FP8/INT8 1, INT4 0.5) + KV cache (layers × KV heads × head size × 2 × bytes × context × concurrent sequences) + an overhead share. Model shape (parameter count, layers, KV heads) comes from the model card and is cited.
- Pick the smallest listed machine shape whose accelerator memory fits; the user can pin a shape instead.
- The result states that quantization trades some quality (more at INT4, and on reasoning or long-context tasks) and that the user must check quality with their own eval set. The engine does not score quality.

**Done when.** Tests show a 70B model needing more accelerators at FP16 than at INT4, with the arithmetic in the line notes; `make check` passes.

### T41 · Lifecycle block: evaluation, tuning, pipelines

**Goal.** Add the monthly cost of keeping the agent good, not only of serving it.

**Files.** `request.py` (`BLOCK_IDS` gains `lifecycle`), `src/ai_cost_compass/providers/gcp/blocks/lifecycle.py` (new), `options.yaml`, `rates/gcp/lifecycle.yaml` (new), `docs/COST_MODEL.md`, tests.

**Details.**
- Offline eval: cases × runs per month × (tokens of the model under test + tokens of the judge model), priced at the chosen models' rates.
- Online eval: share of traffic sampled × turns × judge tokens.
- Human review: hours × hourly rate the user enters. Shown as a user input, not a Google price.
- Tuning: Gemini supervised tuning per training token × epochs, or GPU hours for open models (T39 rates), each run as often as the user says.
- Vertex AI Pipelines per-run fee plus the compute each run uses; GCS for datasets, checkpoints and eval results; Cloud Build minutes.
- Logging and tracing stay in `network_ops`.

**Done when.**
- Every lifecycle line is priced, or null with a reason.
- A template "agent with weekly eval and monthly tuning" estimates with no unpriced lines.
- `make check` passes.

### T42 · Savings levers and cost per conversation

**Goal.** Make the result say what to change and how much it saves.

**Files.** `result.py`, `engine/estimate.py`, `engine/drivers.py`, `docs/CONTRACT.md`, `schema/`.

**Details.**
- Per-unit figures: cost per turn, per conversation and per active user.
- Levers, each re-run through the engine (never estimated by hand):
  - more context caching
  - batch for work that is not interactive
  - routing a share of turns to a cheaper model
  - a cheaper or quantized self-hosted shape
  - committed-use discounts where the catalog prices them
  - scale-to-zero
- Each lever reports the monthly saving (low/likely/high) and any trade-off in words.

**Done when.**
- The example estimate lists at least three levers, each with a saving the engine computed.
- Golden tests still pass.
- `make check` passes.

### T43 · Plain-language assumptions in every result

**Goal.** Let a reader see what the estimate rests on without reading the request JSON: for example "assumed 3,000 input tokens per turn (preset: medium prompt), 30% of input served from cache, 2,000 conversations a day".

**Files.** `result.py`, `engine/estimate.py`, `docs/CONTRACT.md`, `schema/`, CLI output, tests.

**Details.**
- `EstimateResult.assumptions`: a list of `{item, label, value (low/likely/high), unit, source, sentence}`, where `source` is `template`, `preset`, `user` or `derived` (the same values as `CostLine.quantity_source`) and `sentence` is generated from the item's description and value, never written by a model.
- One entry for each input that changed a priced line. Inputs left at a zero default that price nothing are left out.
- The workload (conversations, turns, days, region), the model for each role and the tier come first; then the inputs block by block.
- `compare` and `compare_models` give the shared assumptions once and, for each variant, only the ones that differ.
- The CLI prints the assumptions under the totals; the MCP tools and HTTP routes return them in the result.

**Done when.**
- The example estimate lists its assumptions, and every assumption's value matches the quantity on the lines that use it.
- The schema drift check is clean.
- `make check` passes.

### T44 · More use-case templates

**Goal.** Cover the common agent use cases, so a user can start from one that is close to theirs.

**Files.** `src/ai_cost_compass/providers/gcp/templates/*.yaml`, `options.yaml` (template list), `docs/CONTRACT.md`, `tests/unit/test_options.py`, `agent/` (so the ADK agent can pick the new templates).

**Details.**
- New templates:
  - `document_qa`: Q&A over a knowledge base with RAG
  - `coding_assistant`: long prompts and heavy context caching
  - `text_to_sql`: an analyst agent that queries BigQuery
  - `voice_agent`: speech in and out, if Google prices the speech models per minute or per token; otherwise left out, with the reason in the docs
  - `content_generation`: long answers, mostly batch
- Each template has a description and a header comment giving the basis for its numbers, like the T35 presets.
- Each template's default model is named as a tier (`google:medium` and so on, from T37), so it stays current when the tier map changes.
- The ADK agent's instructions list every template with a one-line description, so it can map a plain-English use case to the nearest template.

**Done when.**
- Every template, old and new, estimates with no unpriced lines.
- Every template runs through `compare_models` without error.
- `make check` passes.

## Phase 10: One answer in every client

The same question asked from ADK, Claude Code, Claude in VS Code and Copilot gave totals from $1,616 to $12,644 a month, because each client's model picked its own template and traffic. These tasks move those choices to the server.

### T45 · Company sizes and bigger data defaults

**Goal.** Let a request say "a mid-size company" and get traffic and a realistic data platform together.

**Files.** `providers/gcp/options.yaml` (`sizes`, `loaded_per_day`), templates, `options.py`, `request.py` (`workload.size`), `resolve.py`, `engine/assumptions.py`, `docs/CONTRACT.md`, `docs/USER_GUIDE.md`.

**Details.**
- Sizes `small`, `mid`, `large`: 200 / 2,000 / 20,000 conversations a day; 1 / 10 / 100 TB scanned a month; active storage of about 90 days of loads plus long-term storage; 10 GB / 100 GB / 1 TB loaded a day through the Storage Write API; basic / standard / heavy logging.
- A size layers between the template and the request; its data settings apply only when the template uses BigQuery.
- Templates that keep business data in BigQuery start at 10 TB scanned over 10 TB stored.

**Done when.**
- A request with `workload.size` resolves, prices with no unpriced lines and lists the size in its assumptions.
- Anything set in the request still wins over the size.
- `make check` passes.

### T46 · quick_estimate: one server-written answer for every client

**Goal.** A use case in words with no volumes gives the same answer in every client.

**Files.** `engine/quick.py`, `request.py`, `result.py`, `server.py`, `http_app.py`, `cli.py`, `scripts/export_schema.py`, `schema/`, templates (`keywords`), `agent/cost_architect/`, docs.

**Details.**
- The server picks the template from the templates' keywords (ties go to the more specific template; no match gives `workflow_operator`).
- Each size is priced; the options file's cheaper versions are tried on mid-size and only real savings are kept.
- `answer_markdown` is written by the server from the result; the MCP text content is that answer; clients are told to show it as it is.

**Done when.**
- The car rental question picks the same template every time and prices all three sizes.
- The MCP tool, HTTP route and CLI return the same answer.
- `make check` passes.

### T47 · Phase 1 scope note and clearer savings wording

**Goal.** Every answer says the tool covers Google Cloud only for now, and savings read naturally.

**Done when.**
- Every result carries `scope`; the README, user guide, MCP instructions and ADK prompt say Phase 1 is Google Cloud only.
- Compare summaries say "saves $X"; the ADK prompt forbids "savings of $-X".
- `make check` passes.

## Phase 11: Phase 1 release

### T48 · Phase 1 release: docs, changelog, version 0.1.0

**Goal.** Everything a reader sees matches what is on main, ready to tag `v0.1.0`.

**Files.** `README.md`, `docs/*.md`, `agent/README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `rates/gcp/*.yaml` (comments and free-tier notes only), `src/ai_cost_compass/data/snapshot.json` (the same notes), `src/ai_cost_compass/__init__.py`.

**Done when.**
- README, ARCHITECTURE, CLIENTS, USER_GUIDE, COST_MODEL and the agent README list seven MCP tools and the `/quick-estimate` route, and describe company sizes and the Phase 1 scope.
- The rate counts in the README match `ai-cost-compass sources`.
- No rate file or snapshot row carries a stale `TODO`; no `price_usd` changed.
- `CHANGELOG.md` has a `[0.1.0]` section covering T01 to T47; `__version__` is `0.1.0`.
- `docs/BUILD_REPORT.md` has a section for T37 to T48.
- `make check` passes and `uv build` makes `ai_cost_compass-0.1.0` artifacts.

---

## Human steps

These are for Ravi (or whoever he assigns). The code editor must not do them.

### H1 · Review the fetched prices
T33 filled 134 of 141 rows; T37 added the model rows (436 rows now, 429 priced: 340 from the catalog, 89 from pages). Read the diff of `rates/gcp/*.yaml` (each catalog row names its SKU; each page row names its page), and decide on the 7 null rows: Gemini 2.5 batch cached input (Google publishes no price) and text-embedding-005 (priced per character). Calls worth a second look are listed in `docs/BUILD_REPORT.md`. After that, `make refresh` keeps catalog rows current; page rows need a re-check when Google changes those pages.

### H2 · Review the golden cases
Check the two cases in `tests/golden/cases/` against the pages they quote. Add a case whenever a Google page gains a worked example the engine can express.

### H3 · Review the preset basis
Read the "Basis for the presets" header in `providers/gcp/options.yaml` and change any number your real traffic contradicts.

### H4 · Create the Billing Catalog API key and repository secret
Done locally: the key is in `.env`. For the weekly `Refresh prices` workflow, also add it as the `GCP_PRICING_API_KEY` repository secret and run the workflow once by hand.

### H5 · Go public
The licence is MIT and `__version__` is `0.1.0` (T48). Making the repository public, setting up PyPI trusted publishing and tagging `v0.1.0` (which runs `release.yml`) are your steps.

### H6 · Deploy (dropped)
Not needed: the project runs locally. `deploy/cloud_run/` and `deploy/agent_engine/` stay as optional guides for anyone hosting their own copy.

### H7 · Try it locally
Terminal 1: `make serve`. Terminal 2: `uv run python examples/mcp_http_client.py`, or `claude mcp add --transport http ai-cost-compass http://127.0.0.1:8080/mcp` and ask Claude Code for the example workload in plain English. Both should match `uv run ai-cost-compass estimate examples/support_chatbot.json`.

### H8 · Review the new model and hardware prices
Read the diff of `rates/gcp/partner_models.yaml` and `rates/gcp/accelerators.yaml`, and check each throughput or model-shape figure against the source it cites.
