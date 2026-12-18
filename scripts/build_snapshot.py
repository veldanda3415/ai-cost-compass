"""Build src/ai_cost_compass/data/snapshot.json from curated rates and the Billing Catalog.

    uv run python scripts/build_snapshot.py [--offline] [--allow-unpriced] [--out PATH]

Strict mode (the default) fails if any curated row has a null price, no source_url, or is
not verified. --allow-unpriced keeps such rows (priced at zero, flagged at run time) and
lists them in the snapshot's ``gaps``. Without --offline the catalog is fetched when
GCP_PRICING_API_KEY is set (from the environment or .env); this script and
refresh_rates.py are the only callers of the network client.

Without a fresh catalog (offline, or no key) the catalog section of the snapshot already at
--out is carried over unchanged, so an offline rebuild never drops the added-service SKUs.
Curated prices always come from rates/gcp/*.yaml; scripts/refresh_rates.py updates them.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from ai_cost_compass.envfile import load_env_file
from ai_cost_compass.pricing.build import StrictBuildError, build_snapshot, write_snapshot
from ai_cost_compass.pricing.store import read_snapshot

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "src" / "ai_cost_compass" / "data" / "snapshot.json"
RATES = ROOT / "rates" / "gcp"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="do not call the Billing Catalog")
    parser.add_argument("--allow-unpriced", action="store_true", help="keep null rows as gaps")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--rates", type=Path, default=RATES)
    parser.add_argument("--date", type=date.fromisoformat, default=None, help="snapshot_date")
    args = parser.parse_args(argv)

    snapshot_date = args.date or datetime.now(UTC).date()
    if not args.offline:
        load_env_file(ROOT / ".env")
    catalog = []
    fresh = False
    if args.offline:
        print("offline: Billing Catalog not fetched")
    elif not os.environ.get("GCP_PRICING_API_KEY"):
        print("GCP_PRICING_API_KEY is not set: Billing Catalog not fetched")
    else:
        from ai_cost_compass.pricing.catalog import CatalogClient, load_allow_list

        allow = load_allow_list(args.rates / "catalog_services.yaml")
        with CatalogClient() as client:
            catalog, missing = client.fetch(allow, snapshot_date)
        fresh = True
        print(f"catalog: {len(catalog)} SKUs from {len(allow.services) - len(missing)} services")
        for name in missing:
            print(f"catalog: service not found: {name}")

    if not fresh and args.out.is_file():
        catalog = read_snapshot(args.out).catalog
        print(f"catalog: carried over {len(catalog)} SKUs from {args.out}")

    try:
        snapshot, notes = build_snapshot(
            args.rates,
            catalog=catalog,
            snapshot_date=snapshot_date,
            strict=not args.allow_unpriced,
            reprice=fresh,
        )
    except StrictBuildError as exc:
        print(exc, file=sys.stderr)
        return 1
    for note in notes:
        print(f"note: {note}")
    write_snapshot(snapshot, args.out)
    print(
        f"wrote {args.out}: {len(snapshot.rates)} rates, {len(snapshot.catalog)} catalog SKUs, "
        f"{len(snapshot.gaps)} gaps, snapshot_date {snapshot.snapshot_date}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
