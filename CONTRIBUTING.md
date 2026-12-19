# Contributing to ai-cost-compass

Thanks for helping. The rules in [`CLAUDE.md`](CLAUDE.md) apply to people too. The most important ones:

- **Never invent a price.** Every price comes from the provider's billing catalog API (`scripts/refresh_rates.py`) or its public pricing page, with the link and the date it was checked. A price neither publishes stays `null` with a note saying why.
- **Money is `Decimal`.** Keep full precision inside the engine, and round to cents only for display.
- **No network at run time.** Only the build-time catalog client (`src/ai_cost_compass/pricing/catalog.py`) may call the network, and a test enforces this.
- **Keep core modules cloud-generic.** Provider-specific code and data live under `src/ai_cost_compass/providers/<provider>/` and `rates/<provider>/`.
- **Secrets stay out of git.** `GCP_PRICING_API_KEY` comes from the environment, a git-ignored `.env` (copy `.env.example`), or a GitHub secret.

## Set up and run the checks

```bash
uv sync --all-extras
make check          # ruff lint + format check, pytest, JSON Schema drift check
```

Individual targets: `make lint`, `make format`, `make test`, `make schema` (regenerate `schema/` from the pydantic models), and `make snapshot` (rebuild the bundled snapshot offline).

CI runs the same checks on Python 3.11 and 3.12 for every pull request.

## Add or fix a rate

Curated rates live in `rates/gcp/*.yaml`, one record per billable unit. The fields are described in [`docs/COST_MODEL.md`](docs/COST_MODEL.md).

1. Find the record by its `id`. Every line of an estimate shows its rate id.
2. Open the record's `source_url`, which is Google's pricing page, and find the list price for that exact unit, tier and region.
3. Set `price_usd` as a string (for example `"0.30"`) in the record's `unit`. Copy any tiers (`tiers`) and free tier (`free_tier.quantity`) exactly as the page shows them.
4. Set `verified_on` to today's date (`YYYY-MM-DD`) and `verified_by` to your GitHub handle. Remove the `TODO` note.
5. If the price changes on a known date, add a second record with `effective_from`, and set `effective_to` on the old one.
6. Rebuild and check:

   ```bash
   uv run python scripts/build_snapshot.py --offline --allow-unpriced   # or strict, without --allow-unpriced, once every row is filled
   uv run python scripts/verify_rates.py --report-only
   make check
   ```

7. Add a line to `rates/PRICE_CHANGELOG.md`, then open a pull request that links the pricing page. A reviewer checks the number against the page before merging.

Rates from the Cloud Billing Catalog (`origin: catalog`) are refreshed weekly by `.github/workflows/refresh-prices.yml`. To change which services are pulled from the catalog, edit `rates/gcp/catalog_services.yaml`.

Golden tests in `tests/golden/cases/` hold Google's own worked pricing examples, and each must match to the cent. When you add a case, include the source link and the date.

## Add a template

Templates are starting points for a request. They live in `src/ai_cost_compass/providers/gcp/templates/<name>.yaml`.

1. Copy an existing template and change `name`, `label` and `description`.
2. Set the `workload` (conversations per day, turns per conversation, region) and each block's `preset` dropdown values. Every value must exist in `providers/gcp/options.yaml`. Use `advanced` items only where a dropdown cannot express what you need.
3. Add the name to the `template` literal in `src/ai_cost_compass/request.py`, then run `make schema`.
4. Run `make check`. The tests resolve every template and price it against the test snapshot.

## Add a provider

Providers are registered in `src/ai_cost_compass/providers/__init__.py` (`REGISTRY`). A provider needs:

```text
src/ai_cost_compass/providers/<provider>/
  __init__.py        # BLOCKS: block id -> module with build_lines() (and optional pending_warnings())
  options.yaml       # dropdowns, values, advanced items, constants
  rate_map.yaml      # billable -> rate id template
  templates/*.yaml   # starting requests
  blocks/*.py        # turn resolved quantities into billable lines
rates/<provider>/
  *.yaml             # curated rate records (catalog-refreshed or read from a pricing page and stamped)
  catalog_services.yaml   # optional allow-list for a price catalog
```

The five block ids (`ai_models`, `knowledge`, `data`, `compute`, `network_ops`) and the request and result contract are shared by every provider. Only the dropdown values, rate ids and pricing logic differ. Do not put provider-specific names in `request.py`, `resolve.py` or `engine/`.

Add the provider to `REGISTRY` (requests name it in `provider`), and add fixture rates to `tests/fixtures/`. Mark the fixtures TEST ONLY and give them obviously fake prices. Add block tests under `tests/unit/blocks/`.

## Pull requests

- Keep each pull request to one change: one rate family, one template, or one feature.
- `make check` must pass. Do not weaken, skip or delete a test to make it pass.
- If you change the request or result models, run `make schema` and commit the regenerated files in `schema/`.
