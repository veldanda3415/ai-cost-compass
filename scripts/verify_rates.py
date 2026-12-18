"""Compare curated prices with the Billing Catalog SKUs they match.

    uv run python scripts/verify_rates.py [--snapshot PATH] [--report-only]

For every curated row with a ``catalog_match`` that matches exactly one SKU in the snapshot's
catalog section, print id, curated price, catalog price and the difference. Exit 1 on any
mismatch unless --report-only. Reads the snapshot only; it never calls the network.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ai_cost_compass.pricing.build import load_curated, match_catalog
from ai_cost_compass.pricing.store import read_snapshot

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--snapshot", type=Path, default=ROOT / "src" / "ai_cost_compass" / "data" / "snapshot.json"
    )
    parser.add_argument("--rates", type=Path, default=ROOT / "rates" / "gcp")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args(argv)

    catalog = read_snapshot(args.snapshot).catalog
    rows = [r for r in load_curated(args.rates) if r.catalog_match is not None]
    print("| rate id | curated | catalog | difference |")
    print("|---|---|---|---|")
    mismatches = 0
    compared = 0
    for row in rows:
        matches = match_catalog(row, catalog)
        if len(matches) != 1:
            print(f"| {row.id} | {row.price_usd} | no unique SKU ({len(matches)}) | |")
            continue
        sku = matches[0]
        if row.price_usd is None or sku.price_usd is None:
            print(f"| {row.id} | {row.price_usd} | {sku.price_usd} | not comparable |")
            continue
        compared += 1
        diff = sku.price_usd - row.price_usd
        if diff != 0:
            mismatches += 1
        print(f"| {row.id} | {row.price_usd} | {sku.price_usd} ({sku.sku_id}) | {diff} |")
    print(f"\n{compared} compared, {mismatches} mismatched, {len(rows)} curated rows with a match")
    if mismatches and not args.report_only:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
