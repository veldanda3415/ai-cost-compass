# Working rules for ai-cost-compass

These rules apply to every coding session in this repository.

## What this project is

ai-cost-compass estimates what an AI agent and the data platform around it will cost per month on a cloud, before anyone builds it. The first provider is Google Cloud (`gcp`). The design is in `docs/ARCHITECTURE.md`, the request and result contract in `docs/CONTRACT.md`, and the pricing rules in `docs/COST_MODEL.md`. The work is split into tasks in `TASKS.md`.

## Rules

1. **Never invent a price.** Every real rate lives in `rates/` with `price_usd: null` and a `TODO` note until a human fills it in from the provider's pricing page and stamps `source_url`, `verified_on` and `verified_by`. Tests use the fake rates in `tests/fixtures/`, which are labelled TEST ONLY.
2. **No UI in this phase.** Do not create `web/`, HTML pages, JavaScript or any front end. The HTTP routes `/estimate`, `/options` and `/catalog` are backend and are in scope.
3. **Deploy nothing.** Write Dockerfiles and deploy scripts, but never run `gcloud run deploy`, an Agent Engine deploy, a PyPI publish, or anything that spends money or makes the repo public.
4. **No network at run time.** Only the build-time catalog client (`src/ai_cost_compass/pricing/catalog.py`) may call the network. The engine, MCP server and HTTP app read the bundled snapshot only. A test enforces this.
5. **The engine does all arithmetic.** The ADK agent never computes a number itself; every figure comes from a tool call.
6. **Money is `Decimal`.** Keep full precision inside; round to cents only for display.
7. **Stay cloud-generic in names.** Provider-specific data and code live under `providers/<provider>/` and `rates/<provider>/`. Core modules (`request.py`, `resolve.py`, `engine/`) must not hard-code Google Cloud service names.
8. **Work in task order.** Follow `TASKS.md`. Update a task's row in the status table when you start it and when its "Done when" checks pass. Do not mark a task done while any of its checks fail.
9. **Keep the contract in one place.** The MCP tool input schemas, the HTTP routes and the ADK agent all use the pydantic models in `request.py` and `result.py`. Do not duplicate them.
10. **Secrets stay out of git.** `GCP_PRICING_API_KEY` comes from the environment or a GitHub secret, never from a file in the repo.

## Commands

- Install: `uv sync --all-extras`
- Lint: `uv run ruff check . && uv run ruff format --check .`
- Test: `uv run pytest`
- All checks: `make check`
