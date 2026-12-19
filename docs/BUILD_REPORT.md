# Build report

Newest build first. The first build's report (T01 to T30) follows the local release section unchanged, so parts of it describe the state before T31.

## Phase 1 release (T37 to T48)

- **Date:** 2026-12-19
- **Branches:** `build/models-now` (PR #3), `build/client-configs` (PR #4), `build/sizes-and-consistency` (PR #5), all merged; `release/phase-1` for T48.
- **Built by:** Claude Code, after these decisions by Ravi: price every per-token model with tiers worked out from price and version (2026-12-18); show small, mid-size and large companies for a question with no volumes, with bigger data defaults, and say "Phase 1: Google Cloud only" in every answer (2026-12-19).

### Summary

- **Prices.** 436 curated rates, 429 priced: 340 from the Cloud Billing Catalog API, 89 from Google's pricing pages. The same 7 stay `null` (Gemini 2.5 batch cached input, text-embedding-005). Snapshot dated 2026-12-18 with 9,869 catalog SKUs for added services.
- **Models.** 42 models in 15 families, each with a high, medium and low tier where the family has them; default `google:medium` (gemini-4-hydrogen in this snapshot).
- **Tools.** Seven MCP tools: `quick_estimate`, `estimate`, `compare`, `compare_models`, `list_options`, `search_catalog`, `pricing_sources`. The same operations as HTTP routes and CLI commands.
- **One answer everywhere.** `quick_estimate` picks the template from the user's words on the server and writes the answer as markdown, so Claude Code, VS Code, Cursor, Kiro, Gemini CLI and the ADK agent all show the same text.
- **Checks.** `make check` passes: lint, format, 399 tests, no schema drift.
- **T48.** Docs brought up to date with T37 to T47; leftover `TODO` free-tier notes and "price_usd is null" headers removed from six rate files and the matching 12 notes patched in the snapshot (no price or date changed; an offline rebuild was not used because it would have reset 119 `verified_on` dates from 2026-12-18 to 2026-12-17); `CHANGELOG.md` 0.1.0; `__version__` 0.1.0.

### What could not be checked here

- Each client by hand: the user re-tests the same vague question in Claude Code, VS Code with Copilot, Cursor, Kiro, Gemini CLI and the ADK agent (H7).
- The weekly `Refresh prices` workflow on GitHub, which needs the repository secret (H4).
- Tagging `v0.1.0`, going public and PyPI (H5).

### Known follow-ups

- `rates/gcp/*.yaml` `verified_on` for catalog rows says 2026-12-17 while the bundled snapshot says 2026-12-18; the next `make refresh` brings them together.
- Self-hosted models, quantization, the lifecycle block and savings levers are T39 to T42.

---

## Local release (T31 to T36)

- **Date:** 2026-12-17
- **Branch:** `build/local-first`, from `build/first-release`
- **Built by:** Claude Code, after these decisions by Ravi: fetch prices instead of typing them, run locally with nothing hosted, MIT licence, and try MCP with a server in one terminal and a client in another.

### Summary

- **Prices.** 134 of the 141 curated rates are filled: 119 from the Cloud Billing Catalog API (each row names its SKU), 15 from Google's pricing pages (each row names its page). Seven stay `null` because Google publishes no price for them: batch-mode cached input for the three Gemini 2.5 models, and text-embedding-005, which is priced per character. `verify_rates.py`: 119 compared, 0 differ.
- **Refresh.** `make refresh` (or the weekly workflow) fetches the catalog and rewrites only the rows Google repriced; the diff of `rates/gcp/*.yaml` is the review. Estimating never calls the network.
- **Results.** The example request now estimates at $369 / $1,192 / $2,924 a month (low, likely, high) with no unpriced lines; every template prices fully.
- **Checks.** `make check` passes: lint, format, 309 tests, no skips, no schema drift. The sample client was run against `make serve` in a separate process.
- **Golden tests.** Two cases from Google's pages (GKE cluster credit, Agent Search storage). The Gemini and Agent Engine pages have no worked example the engine can reproduce; `tests/golden/README.md` lists every page checked.
- **Presets.** Values kept; the `TODO tune` markers are replaced by a documented basis at the top of `options.yaml`.

### Judgement calls to review (H1)

Each is written in the row's `notes` or `catalog_match.note` too.

| Rows | Call | Why |
|---|---|---|
| Gemini 2.5 `us-central1` rows | Priced from the global SKUs | The pricing page lists no regional price or surcharge for Gemini 2.5 (it does for Gemini 3 and later), and the catalog has global SKUs only. |
| Gemini 2.5 Flash Priority input, <=200K | Priced from the long-context SKU | The catalog has only the long-context Priority SKU; the page lists $0.54 for both bands. |
| Gemini 2.5 Flash-Lite, >200K rows | Same SKU as <=200K | Flash-Lite has one price at any context length. |
| Gemini 2.5 batch cached input (6 rows) | Left `null` | Neither the page nor the catalog has a price. A batch request with caching shows as unpriced. |
| text-embedding-005 | Left `null` | Priced per 1,000 characters ($0.000025); the engine counts tokens. The default, gemini-embedding-001, is priced. |
| Grounding with Google Search | $35 per 1,000; 45,000 free a month | The page gives 1,500 free a day for Flash and Flash-Lite (10,000 for Pro). The engine only has monthly allowances, so 1,500 x 30 was used; Pro users get more free. |
| Agent Engine | $0.085 per vCPU-hour, $0.009 per GiB-hour, no free tier | Google's unified Agent Platform pricing (Sessions and Memory Bank billing from 2026-09-01). The page lists no free tier, so the free quantity is 0. Session events and Memory Bank operations are priced per 1M writes and 3M reads (one vCPU-hour each). |
| Vector Search | Node-hours from the e2-standard-16 SKU; query $0; storage row = $3.00 per GiB build | Vector Search bills serving nodes and index builds, not queries or storage. The storage row carries the build price on the index size, which means one full rebuild a month. The newer storage-optimized tier ($2.30 per capacity-unit-hour) is not modelled. |
| RAG Engine | $0 for queries and storage | RAG Engine has no charge of its own; a RAG-managed database is billed as a Spanner instance, which is not in the estimate. Add Cloud Spanner under `extras` to include it. |
| Agent Search queries | Standard edition, $1.50 per 1,000, 10,000 free a month | Enterprise is $4.00 per 1,000, and Advanced Generative Answers another $4.00. |
| BigQuery storage (4 rows) | 10 GiB free on each | Each catalog SKU carries its own 10 GiB free tier, so a workload using several storage types gets the allowance more than once. |
| Load balancer | Forwarding rule from the "Minimum" SKU ($0.025 an hour, covers the first five rules); data processed from the outbound SKU | Inbound processing is a separate SKU at the same price. |
| Cloud NAT gateway | $0.0014 an hour | The catalog bills gateway uptime per VM-hour, up to 32 VMs per gateway. |
| Interconnect | $0.01 per Gbps-hour from the 10 Gbps attachment; egress at the US local rate ($0.02 per GiB) | Larger attachments are the same price per Gbps. |
| Model Armor | Project-level Security Command Center Premium SKU (2M tokens free, then $0.10 per 1M) | Organization-level and subscription SKUs differ. |
| GKE cluster fee | One row with the 744-hour credit | The credit covers zonal and Autopilot clusters, not regional ones. |
| Internet and inter-region egress | Catalog tiers, including 1 GiB free a month | The catalog's first tier is free. |
| Looker Studio Pro | $9 per user per project per month | Google now calls it Data Studio Pro. |

### Models

Rates exist only for Gemini 2.5 Flash, Flash-Lite and Pro, and the dropdown aliases point at them. The catalog and the pricing page already list Gemini 3.x and 4 (Gemini 3 and later have separate global and regional prices, and some Gemini 3.x Flash prices are introductory until 2026-12-31). Adding them is a product decision; it would need new rows with `catalog_match` patterns, plus effective dates for the introductory prices.

### What could not be checked here

- The weekly `Refresh prices` workflow on GitHub: it needs the repository secret (H4).
- The agent with a real model, and MCP inside Claude Code: no model credentials or interactive client in this session (H7).

---

# First release (T01 to T30)

- **Date:** 2026-12-17
- **Branch:** `build/first-release`
- **Built by:** Claude Code, working through `TASKS.md` in order. Each task is one commit whose message starts with the task id.

## Summary

All 30 build tasks are **done**, and none are blocked. `make check` passes from a fresh clone: ruff lint and format, **292 tests passed and 2 skipped**, and no schema drift. The engine, CLI, MCP server (stdio and stateless HTTP), HTTP routes, container, deploy scripts, ADK agent, eval cases, docs and release workflow are all in place.

**Every real price is still a placeholder.** All 141 curated rates in `rates/gcp/` have `price_usd: null` and a `TODO`, so an estimate today prices those lines at zero. It lists them as unpriced and shows the `unpriced_rates` warning. The arithmetic is tested against fake rates labelled TEST ONLY in `tests/fixtures/`. Totals become meaningful once human step H1 is done.

## Versions pinned

| Component | Version used | Pin |
|---|---|---|
| Python | 3.12.15 (`.python-version`); CI also runs 3.11 | `requires-python >=3.11` |
| uv | 0.13.5 | `uv.lock` committed; the Dockerfile copies `ghcr.io/astral-sh/uv:0.13.5` |
| MCP Python SDK (`mcp`) | 2.3.0 | `mcp>=2.3.0,<3` |
| google-adk | 2.17.0 (with google-genai 3.11.1) | `google-adk>=2.17.0,<3` |
| pydantic | 2.14.4 | `pydantic>=2.9,<3` |
| uvicorn / starlette | 0.58.0 / 1.10.0 | `uvicorn>=0.30`, `starlette>=0.40` |
| httpx (build-time catalog client only) | 0.29.0 | `httpx>=0.27` |
| ruff / pytest | 0.17.8 / 9.2.0 | dev extra |

The MCP server supports protocol revision **2026-07-28**: it is stateless, with no protocol sessions and no initialize handshake, and it answers `server/discover`. This was checked with the SDK client over stdio and over HTTP, both in `mode="auto"` and pinned to `mode="2026-07-28"`. Clients that still use the handshake are also answered.

## Tasks

| # | Task | Status | How it was checked |
|---|---|---|---|
| T01 | Repo scaffold and tooling | done | `uv sync --all-extras`, ruff and pytest pass |
| T02 | CI workflow | done | YAML parses; the 3.11/3.12 matrix runs on the pull request |
| T03 | Request models | done | unit tests |
| T04 | Options file and templates | done | every template resolves; preset numbers marked `# TODO tune` (H3) |
| T05 | Resolver | done | unit tests |
| T06 | Result models, schema export, example | done | `make schema-check` clean |
| T07 | Rate records, curated placeholders, rate map | done | 141 rows, all null with a TODO and a real `source_url`; rate-file tests |
| T08 | Billing Catalog client and allow-list | done | tested on recorded API responses; the live API was not called |
| T09 | Snapshot builder, store, verify script | done | strict build fails listing 158 gaps (as expected); `make snapshot` works without a key |
| T10 | Weekly price refresh workflow | done | YAML parses; not run on GitHub (needs the H4 secret) |
| T11 | Pricing core | done | unit tests (free tiers, tiers, units, Decimal) |
| T12 to T16 | The five blocks | done | block tests on the TEST ONLY fixture snapshot |
| T17 | Added services and catalog search | done | unit tests |
| T18 | `estimate()` | done | unit tests; low ≤ likely ≤ high for every block |
| T19 | Drivers | done | unit tests |
| T20 | Compare | done | unit tests |
| T21 | Golden tests, no-network test, CLI | done | no-network test passes; golden cases are placeholders that skip until H2 |
| T22 | MCP server over stdio | done | `tests/integration/test_mcp_stdio.py` (real subprocess, SDK client) |
| T23 | Stateless streamable HTTP and plain routes | done | `tests/integration/test_http.py`; also served with uvicorn and called with curl |
| T24 | Container and Cloud Run deploy script | done | `bash -n` and `--dry-run` pass; the image was built and run and answered `/healthz` and `/estimate` (see below) |
| T25 | ADK agent | done | `tests/unit/test_agent_config.py`; the ADK toolset lists the five tools over stdio; `adk web agent` starts |
| T26 | ADK evaluation cases | done | `tests/unit/test_agent_eval.py` loads them with ADK's eval loader |
| T27 | Agent Engine deploy script | done | `--dry-run` tested with sockets disabled |
| T28 | README and contributor docs | done | quick-start commands run (uv, `uvx --from .`, pip) |
| T29 | Packaging and release workflow | done | `uv build` works; the wheel installs in a fresh venv and `ai-cost-compass sources` runs; the wheel contains `data/snapshot.json`, the provider YAML files and `data/PRICE_CHANGELOG.md` |
| T30 | Fresh-clone check and build report | done | see below |

## Test counts

| Suite | Result |
|---|---|
| `tests/unit` (including block tests) | 273 passed |
| `tests/integration` (stdio MCP, HTTP, example) | 18 passed |
| `tests/golden` | 1 passed, 2 skipped (the `TODO_` placeholder cases wait for H2) |
| **Total (`make check`)** | **292 passed, 2 skipped** |

## Fresh-clone check (T30)

The branch was cloned into an empty temporary directory, and these commands were run there:

| Command | Result |
|---|---|
| `uv sync --all-extras` | ok |
| `make check` | ok: ruff clean, 292 passed, 2 skipped, no schema diff |
| `make snapshot` | ok: 141 rates, 0 catalog SKUs, 158 gaps; the rebuilt file matches the committed one |
| `uv run ai-cost-compass estimate examples/support_chatbot.json` | ok: prints the table, `Unpriced lines: 28` and the `unpriced_rates` warning |
| `uv run ai-cost-compass search "pub sub"` | ok: "No matching SKUs" plus a note that the snapshot has no catalog section yet (H4) |
| `uv run pytest tests/integration/test_mcp_stdio.py tests/integration/test_http.py` | ok: 15 passed |
| `PROJECT_ID=x bash deploy/cloud_run/deploy.sh --dry-run` | ok: prints the commands, runs no gcloud |
| `uv run python deploy/agent_engine/deploy.py --dry-run` (with the four env vars) | ok: prints the config, no network |

## What could not be checked here

- **Real prices and totals.** No rate is filled in (H1), so no real dollar figure has been checked. All pricing logic is tested only against the TEST ONLY fixture.
- **Google's worked examples.** The golden cases are placeholders (H2).
- **The live Cloud Billing Catalog API.** No API key is available (H4). The client is tested on recorded responses in `tests/fixtures/catalog/`, and the five `prefer: catalog` rows use best-guess `catalog_match` patterns that need checking against the live catalog.
- **GitHub workflows.** `refresh-prices.yml` and `release.yml` were checked only by parsing them and by a test of the release triggers. They have not been run on GitHub. CI (`ci.yml`) passed on the pull request for Python 3.11 and 3.12.
- **Docker Engine.** On this machine, `docker` is podman 5.7.0 behind the Docker CLI. The image was built with `docker build -t ai-cost-compass .` and run with `docker run -p 8080:8080`. It answered `/healthz` and `/estimate` with 200, served MCP at `/mcp`, and ran as a non-root user. It was not built with Docker Engine itself or by Cloud Build.
- **`adk web` with a model.** `uv run adk web agent` started and served locally. No conversation was run, because there are no Gemini or Vertex AI credentials here, so the agent's behaviour with a real model is unchecked.
- **ADK evals with a model.** `adk eval` needs model credentials and is billed. Only the eval files' loading, the validity of the expected requests and the custom metrics were tested.
- **Deploys.** Nothing was deployed: no Cloud Run service and no Agent Engine instance (H6). Only the dry runs were checked.
- **MCP clients.** The Claude Code, Claude Desktop and Gemini CLI configs in `docs/CLIENTS.md` were not tried in those clients (H7). The server was exercised with the MCP Python SDK client.
- **Python 3.11 locally.** Only 3.12 was used locally. CI passed on 3.11, and `pip install` from the clone was also checked on Python 3.14.

## Human steps left (H1 to H7)

| Step | What it needs |
|---|---|
| **H1** Fill and verify every curated rate | For each of the 141 rows in `rates/gcp/*.yaml`, open its `source_url`, copy the list price into `price_usd` (and the tiers and free-tier quantity), and set `verified_on` and `verified_by`. Check the placeholder model ids (`gemini-2.5-*`) against the current Gemini pricing page and rename or add models as needed (aliases are in `providers/gcp/options.yaml`). Add regional rows for regions other than `us-central1` if you want them. Then run `uv run python scripts/build_snapshot.py --offline` (strict) until it reports no gaps, run `scripts/verify_rates.py`, and commit `src/ai_cost_compass/data/snapshot.json`. |
| **H2** Golden tests | Copy each worked example from Google's Gemini and Agent Platform pricing pages into `tests/golden/cases/`, with its link and date, following `tests/golden/README.md`. Remove the `TODO_` prefix. Each case must match to the cent. |
| **H3** Tune presets | Replace every `# TODO tune` number in `providers/gcp/options.yaml` and the templates: tokens per turn, seconds per turn, corpus sizing, egress per answer, and so on. |
| **H4** Billing Catalog key | Create an API key restricted to the Cloud Billing API in your own project, and add it as the `GCP_PRICING_API_KEY` repository secret. Run the "Refresh prices" workflow once by hand, and check the `prefer: catalog` rows' `catalog_match` patterns against what it pulls. |
| **H5** Licence, public repo, PyPI | Confirm Apache-2.0. Make the repository public. Set up PyPI trusted publishing for `release.yml` and create a GitHub environment named `pypi` (the workflow publishes only when it exists). Set `__version__` to `0.1.0` and tag `v0.1.0`. |
| **H6** Deploy | `PROJECT_ID=... bash deploy/cloud_run/deploy.sh`, then `deploy/agent_engine/deploy.py` with the Cloud Run URL and a service account that has `roles/run.invoker`. Both READMEs explain the costs and how to remove the deployments. |
| **H7** Try the clients | Add the server to Claude Code and Gemini CLI using `docs/CLIENTS.md`. Ask for the example workload in plain English and check that both give the same figures as `ai-cost-compass estimate examples/support_chatbot.json`. |

## Decisions made during the build

Where the docs were ambiguous, the simplest option that kept every check passing was chosen.

**Tooling and contract**

- Python 3.12 is pinned for development with `.python-version`, because the machine's default Python is 3.14. The package supports 3.11 and later.
- Quantities serialise as JSON numbers. Money serialises as strings rounded half-even to cents for display. `summary.exact_monthly` keeps full precision.
- `AdvancedItem.quantity` is optional for choice items, which take their value from `attributes.value` (for example `gemini.endpoint`). List items (`compute.tool_services`) take `name`, `vcpu` and `gib` attributes, with quantity in seconds per turn.
- The template name is `workload.template`, as in the example request.
- The `values` lists on workload fields are suggestions and are not enforced. `batch_extraction` uses 1 turn.
- A `compare-request` schema was added alongside the other three. Variant names must be unique and cannot be `base`. The base is reported separately with rank 0.

**Resolver and rates**

- Option item defaults are tagged with source `template`. Template advanced items apply after presets.
- The echo holds the request (with presets filled in), the choices, the workload totals and the resolved quantities.
- The placeholder model ids are `gemini-2.5-flash`, `gemini-2.5-flash-lite` and `gemini-2.5-pro`. H1 should update them to the current models.
- Regional Gemini rows exist only for the Standard tier. Regional rates carry the region in their id, and only `us-central1` placeholders exist. A missing rate raises `RateNotFound` and never falls back.
- `effective_from: null` means the rate has no start date. Free-tier quantities stay null: strict mode counts them as gaps, and at run time they count as 0.
- `price_run` groups lines by (rate id, recurrence) and applies the free tier before the tiers.
- An empty catalog section turns extras into unpriced lines, not errors. An unknown `sku_id` falls back to a name match and adds a `catalog_match_by_name` warning.

**Engine**

- Per-conversation figures are computed separately in each run.
- When `network_ops` is at its defaults, derived overhead lines (internet egress from answer tokens, plus a load-balancer rule) replace the preset load-balancer and egress lines. Their origin is `derived`.
- Google Search grounding queries are the turns times the grounding share, plus any extra queries.
- Sessions and Memory Bank follow the `runs_on` preset. GKE replica-hours are max(max(warm, 1) × hours, busy hours). Cloud Run with warm instances or always-allocated CPU is priced per instance; otherwise it is priced per request.
- Drivers whose swing cannot be priced because their rates are unpriced are still reported, with `monthly_swing: null`.
- The rate-change warning looks 90 days ahead of `as_of`.

**MCP server and HTTP**

- The MCP server uses MCP SDK 2.3.0's `MCPServer`, which serves protocol revision 2026-07-28 and still answers clients that use the handshake.
- Tool errors that come from bad input (an unknown dropdown value or item, schema errors, a missing rate) are returned as MCP tool errors (`isError`) that list the allowed values, never as tracebacks.
- `/mcp` runs with `stateless_http=True` and `json_response=True`: there are no session ids, and each request gets one JSON reply.
- The app passes `host="0.0.0.0"` to the SDK. That turns off the SDK's localhost-only DNS-rebinding check, which would otherwise reject the Cloud Run host name. On Cloud Run, access is controlled by IAM (`--no-allow-unauthenticated`).
- The plain routes return 422 with `{"error", "details"}` for schema and resolver errors, and 400 for a body that is not JSON. `/catalog` accepts a `limit` from 1 to 100.
- The HTTP tests drive `/mcp` in-process through `httpx2.ASGITransport`, using the HTTP client library the MCP SDK itself uses.
- `rates/PRICE_CHANGELOG.md` is force-included in the wheel as `ai_cost_compass/data/PRICE_CHANGELOG.md`, so the `compass://price-changelog` resource works from an installed package and in the container. This was done in T24, ahead of T29.

**Deploy and agent**

- The Cloud Run deploy uses 1 vCPU, 512 MiB, at most 3 instances, `--min-instances 0` and port 8080.
- The agent's default model is `gemini-3.5-flash`, ADK 2.17's built-in default. You can change it with `COMPASS_AGENT_MODEL`.
- By default the agent starts `ai-cost-compass-mcp` over stdio, or `python -m ai_cost_compass.server` if the script is not on PATH. When `COMPASS_MCP_URL` is set it uses streamable HTTP instead. When `COMPASS_MCP_AUDIENCE` is set, a header provider adds a Google identity token from `google.oauth2.id_token.fetch_id_token`.
- The eval cases check the tool trajectory in order by name (`list_options`, then `estimate`, then `compare`). Two custom ADK metrics (`cost_architect/eval_metrics.py`) check the key request fields and the loose response wording. The reference replies contain no figures.
- `deploy/agent_engine/deploy.py` wraps `adk deploy agent_engine`, ADK 2.17's supported path, because the Vertex AI SDK is not a dependency. It stages a copy of the agent with a generated `.env` and `requirements.txt`. The deployed agent talks to Cloud Run over HTTP, so it does not need the `ai-cost-compass` package.
- `STAGING_BUCKET` is still required, as `TASKS.md` says, and must start with `gs://`. ADK 2.17 marks the flag deprecated and unused, so the script does not pass it on.

**Docs and release**

- The README's sample output shows the real current output: zeros with unpriced lines. Figures from the fixture are not shown, so that no fake price can be mistaken for a real one.
- The README quick start runs from a clone (`uv`, `uvx --from .`, `pip install ".[mcp]"`), because the package is not on PyPI yet.
- The release workflow runs only on `v*` tags. It fails if the tag does not match `__version__`. It publishes to PyPI with trusted publishing only after checking through the API that the `pypi` environment exists, because naming a missing environment in a job would create it.
