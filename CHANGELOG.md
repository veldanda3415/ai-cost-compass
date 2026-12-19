# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Price changes are listed separately in [`rates/PRICE_CHANGELOG.md`](rates/PRICE_CHANGELOG.md).

## [Unreleased]

## [0.1.0] - 2026-12-19

Phase 1, the first release: Google Cloud only, run on your own machine. It covers the first build (tasks T01 to T30 in `TASKS.md`), the local release (T31 to T36), models (T37, T38, T43, T44), project-level MCP client configs, and company sizes with one answer in every client (T45 to T47). Prices are list prices from the snapshot dated 2026-12-18.

### Company sizes and consistent answers

- **Company sizes.** `workload.size` (`small`, `mid`, `large`) sets conversations per day, BigQuery scans, active and long-term storage, daily loads and logging together. Mid-size: 2,000 conversations a day, 10 TB scanned a month, 10 TB active plus 20 TB long-term storage, about 100 GB loaded a day.
- **Bigger data defaults.** A new `loaded_per_day` dropdown prices the Storage Write API. Templates that keep business data in BigQuery start at 10 TB scanned over 10 TB stored (was 1 TB); `support_chatbot` at 1 TB (was 100 GB).
- **`quick_estimate`.** A new MCP tool, `POST /quick-estimate` and `ai-cost-compass quick`: a use case in words is priced at every size, with the template picked on the server and the whole answer written by the server, so every client shows the same thing.
- **Scope note.** Every result says that Phase 1 covers Google Cloud only.
- **Clearer savings.** Compare summaries say "saves $X" rather than a negative delta; the ADK agent is told to do the same and to name models by the ids the tools return.

### Models, assumptions and templates

- **Every per-token model on Vertex AI.** 42 models in 15 families: Gemini 2.5 to Gemini 4 and Gemini 3.8 Live, plus partner and open models (Claude, GPT, Grok, Muse, Llama, gpt-oss, Gemma, DeepSeek, Qwen, GLM, Kimi, MiniMax, Mistral), priced from the Billing Catalog or the partner-models pricing page.
- **Model tiers.** `<family>:<tier>` (high, medium, low) is worked out from version and list price, so the newest models are picked up on refresh. The default model is `google:medium`.
- **`compare_models`.** A new MCP tool, `POST /compare-models` and `ai-cost-compass compare-models`: one workload priced on several models, ranked by cost.
- **Plain-language assumptions** in every estimate, compare and compare_models result, each with where it came from (request, preset or template default).
- **Ten templates.** New: `document_qa`, `coding_assistant`, `text_to_sql`, `voice_agent` (audio tokens on the Gemini Live API) and `content_generation`.
- **User guide.** `docs/USER_GUIDE.md`: installing, connecting an assistant over MCP, what to provide, reading and refining results.

### MCP client configs

- Opening the clone sets up the MCP server for Claude Code (`.mcp.json`), VS Code with Copilot (`.vscode/mcp.json`), Cursor (`.cursor/mcp.json`), Kiro (`.kiro/settings/mcp.json`) and Gemini CLI (`.gemini/settings.json`).

### Local release

- **Real prices.** 134 of 141 rates filled: 119 from the Cloud Billing Catalog API, 15 from Google's pricing pages; 7 left empty where Google publishes no price. See `rates/PRICE_CHANGELOG.md`.
- **Price refresh.** `scripts/refresh_rates.py` and `make refresh` write current catalog prices into `rates/gcp/*.yaml`; catalog matches convert units and free tiers. The bundled snapshot carries the catalog for added services.
- **Run locally.** `.env.example`; the HTTP server binds to `127.0.0.1` by default (`make serve`); `examples/mcp_http_client.py` connects from a second terminal. Deploy guides are optional.
- **Golden tests** from Google's worked examples, and a documented basis for the usage presets.
- **Licence** changed from Apache-2.0 to MIT.

### First build

### Added

- **Contract.** Pydantic request, options and result models (`request.py`, `options.py`, `result.py`), with JSON Schemas generated into `schema/` and a CI drift check.
- **Google Cloud provider.** `options.yaml` with five blocks, their dropdowns and advanced items; five templates (support chatbot, workflow operator, research analyst, multi-agent orchestrator, batch extraction); a rate map; and a resolver that layers template, preset, advanced and extras quantities.
- **Rates and snapshot.** 141 curated placeholder rate records with source pages, a Cloud Billing Catalog client and allow-list, the snapshot builder (strict and `--allow-unpriced`), `verify_rates.py`, `diff_snapshot.py`, the bundled `data/snapshot.json`, and a weekly price-refresh workflow that opens a pull request.
- **Engine.** Decimal pricing with free tiers and tiered prices; blocks for AI models, knowledge and RAG, data and analytics, compute and runtime, and networking and operations (with a derived overhead line); added services from the catalog; `estimate()` with three full runs (low, likely, high), per-block totals, per-conversation figures, warnings and an echo; drivers and the biggest line; `compare()` for up to six variants.
- **CLI.** `ai-cost-compass estimate | compare | options | search | sources`.
- **MCP server.** `ai-cost-compass-mcp` over stdio with the tools `estimate`, `compare`, `list_options`, `search_catalog` and `pricing_sources`, plus template and price-changelog resources. Built on MCP Python SDK 2.3, protocol revision 2026-07-28.
- **HTTP app.** `ai-cost-compass-http`: stateless streamable HTTP at `/mcp` plus `POST /estimate`, `POST /compare`, `GET /options`, `GET /catalog` and `GET /healthz`.
- **Deploy.** A Dockerfile and a Cloud Run deploy script with `--dry-run`; an Agent Engine deploy script with `--dry-run`.
- **ADK agent.** `agent/cost_architect` (google-adk 2.17), connecting over stdio or streamable HTTP with an identity token, plus three ADK eval cases with custom metrics.
- **Tests.** Unit, block, integration (stdio MCP, HTTP), no-network and golden-test scaffolding (golden cases wait for H2).
- **Docs.** README, CONTRIBUTING, `docs/CLIENTS.md` and `docs/BUILD_REPORT.md`.
- **Release.** A release workflow on `v*` tags that builds, checks, attaches the artifacts to a GitHub release, and publishes to PyPI with trusted publishing only when the `pypi` environment exists.
