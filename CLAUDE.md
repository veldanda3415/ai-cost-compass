# Working rules for ai-cost-compass

These rules apply to every coding session in this repository.

## What this project is

ai-cost-compass estimates what an AI agent and the data platform around it will cost per month on a cloud, before anyone builds it. The first provider is Google Cloud (`gcp`). The design is in `docs/ARCHITECTURE.md`, the request and result contract in `docs/CONTRACT.md`, and the pricing rules in `docs/COST_MODEL.md`. The work is split into tasks in `TASKS.md`.

## Rules

1. **Never invent a price.** Every real rate lives in `rates/` and comes from one of two sources: the provider's billing catalog API (rows with `prefer: catalog` and a `catalog_match`, written by `scripts/refresh_rates.py`, stamped `verified_by: cloud-billing-catalog`), or the provider's public pricing page (stamped with that page as `source_url`, the date in `verified_on` and who read it in `verified_by`). A price neither source publishes stays `null` with a note saying why. A human reviews every price change before it is merged. Tests use the fake rates in `tests/fixtures/`, which are labelled TEST ONLY.
2. **No UI in this phase.** Do not create `web/`, HTML pages, JavaScript or any front end. The HTTP routes `/estimate`, `/options` and `/catalog` are backend and are in scope.
3. **Deploy nothing; run locally.** The project is run locally (CLI, MCP server over stdio or local HTTP). The Dockerfile and deploy scripts are optional extras for people who want to host it themselves; never run `gcloud run deploy`, an Agent Engine deploy, a PyPI publish, or anything that spends money or makes the repo public.
4. **No network at run time.** Only the build-time catalog client (`src/ai_cost_compass/pricing/catalog.py`, used by `scripts/refresh_rates.py` and `scripts/build_snapshot.py`) may call the network. The engine, MCP server and HTTP app read the bundled snapshot only. A test enforces this.
5. **The engine does all arithmetic.** The ADK agent never computes a number itself; every figure comes from a tool call.
6. **Money is `Decimal`.** Keep full precision inside; round to cents only for display.
7. **Stay cloud-generic in names.** Provider-specific data and code live under `providers/<provider>/` and `rates/<provider>/`. Core modules (`request.py`, `resolve.py`, `engine/`) must not hard-code Google Cloud service names.
8. **Work in task order.** Follow `TASKS.md`. Update a task's row in the status table when you start it and when its "Done when" checks pass. Do not mark a task done while any of its checks fail.
9. **Keep the contract in one place.** The MCP tool input schemas, the HTTP routes and the ADK agent all use the pydantic models in `request.py` and `result.py`. Do not duplicate them.
10. **Secrets stay out of git.** `GCP_PRICING_API_KEY` comes from the environment, a git-ignored `.env` (copy `.env.example`), or a GitHub secret, never from a committed file.

## Commands

- Install: `uv sync --all-extras`
- Lint: `uv run ruff check . && uv run ruff format --check .`
- Test: `uv run pytest`
- All checks: `make check`
- Refresh prices (needs `GCP_PRICING_API_KEY` in `.env`): `make refresh`
