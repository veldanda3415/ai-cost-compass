.PHONY: install lint format test schema schema-check snapshot check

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

check: lint test schema-check
