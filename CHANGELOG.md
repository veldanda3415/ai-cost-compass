# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Price changes are listed separately in [`rates/PRICE_CHANGELOG.md`](rates/PRICE_CHANGELOG.md).

## [Unreleased]

The first build (tasks T01 to T30 in `TASKS.md`) and the local release (T31 to T36).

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
