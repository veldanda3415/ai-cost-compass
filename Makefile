.PHONY: install lint format test schema schema-check snapshot refresh serve check

install:
	uv sync --all-extras

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

test:
	uv run pytest

schema:
	@if [ -f scripts/export_schema.py ]; then uv run python scripts/export_schema.py; else echo "schema export not available yet"; fi

schema-check: schema
	@if [ -d schema ]; then git diff --exit-code schema/; fi

snapshot:
	uv run python scripts/build_snapshot.py --offline --allow-unpriced

# Fetch current prices into rates/gcp/*.yaml and rebuild the snapshot (needs .env with
# GCP_PRICING_API_KEY; copy .env.example). Review the diff before committing it.
refresh:
	uv run python scripts/refresh_rates.py
	uv run python scripts/build_snapshot.py --allow-unpriced
	uv run python scripts/verify_rates.py --report-only | tail -n 1

# Run the MCP server over streamable HTTP on http://127.0.0.1:8080/mcp (plus /estimate etc.).
serve:
	uv run ai-cost-compass-http

check: lint test schema-check
