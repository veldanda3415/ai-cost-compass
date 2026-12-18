"""Fetch current prices from the Cloud Billing Catalog and write them into rates/gcp/*.yaml.

    uv run python scripts/refresh_rates.py [--dry-run] [--save-catalog PATH] [--catalog PATH]

Reads GCP_PRICING_API_KEY from the environment or from .env in the repository root. For every
``prefer: catalog`` row whose ``catalog_match`` finds exactly one SKU, the row's price, tiers,
free-tier quantity, sku_id and verification stamp are rewritten; rows Google has not repriced
are left alone. Then rebuild the snapshot with ``scripts/build_snapshot.py --offline``.

--save-catalog writes the fetched catalog rows to a JSON file and --catalog reads them back
instead of calling the network, so matches can be tuned without refetching.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from ai_cost_compass.envfile import load_env_file
from ai_cost_compass.pricing.build import load_curated
from ai_cost_compass.pricing.models import RateRecord
from ai_cost_compass.pricing.refresh import apply_catalog, uncovered_models

ROOT = Path(__file__).resolve().parents[1]
RATES = ROOT / "rates" / "gcp"


def fetch_catalog(rates: Path) -> list[RateRecord]:
    from ai_cost_compass.pricing.catalog import CatalogClient, load_allow_list

    allow = load_allow_list(rates / "catalog_services.yaml")
    with CatalogClient() as client:
        catalog, missing = client.fetch(allow, datetime.now(UTC).date())
    print(f"catalog: {len(catalog)} SKUs from {len(allow.services) - len(missing)} services")
    for name in missing:
        print(f"catalog: service not found: {name}")
    return catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rates", type=Path, default=RATES)
    parser.add_argument("--dry-run", action="store_true", help="report changes, write nothing")
    parser.add_argument("--save-catalog", type=Path, help="write fetched catalog rows here")
    parser.add_argument("--catalog", type=Path, help="read catalog rows from this file")
    args = parser.parse_args(argv)

    if args.catalog:
        raw = json.loads(args.catalog.read_text(encoding="utf-8"))
        catalog = [RateRecord.model_validate(r) for r in raw]
        print(f"catalog: {len(catalog)} SKUs read from {args.catalog}")
    else:
        load_env_file(ROOT / ".env")
        catalog = fetch_catalog(args.rates)
        if args.save_catalog:
            args.save_catalog.write_text(
                json.dumps([r.model_dump(mode="json") for r in catalog]), encoding="utf-8"
            )

    changes, notes = apply_catalog(args.rates, catalog, write=not args.dry_run)
    for note in notes:
        print(f"not priced from catalog: {note}")
    print(f"\n{len(changes)} rows {'would change' if args.dry_run else 'changed'}")
    for change in changes:
        print(f"  {change.rate_id}: {change.old} -> {change.new} [{change.sku_id}]")

    from ai_cost_compass.pricing.catalog import load_allow_list

    spec = load_allow_list(args.rates / "catalog_services.yaml").model_skus
    if spec is not None:
        new_models = uncovered_models(catalog, load_curated(args.rates), spec)
        print(f"\n{len(new_models)} models in the catalog that no rate row prices")
        for name in new_models:
            print(f"  {name}")
        if new_models:
            print("Price them and add them to the models list in options.yaml (task H8).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
