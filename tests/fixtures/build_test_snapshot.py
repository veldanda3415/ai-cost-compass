"""Regenerate ``tests/fixtures/test_snapshot.json``: TEST ONLY fake rates.

Takes every curated row id and unit from ``rates/gcp/*.yaml`` (so the fixture never drifts
from the real rate list) and gives it an obviously fake round price. NONE OF THESE NUMBERS
IS A REAL PRICE.

    uv run python tests/fixtures/build_test_snapshot.py
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name("test_snapshot.json")
TEST_ONLY = "TEST ONLY - not a real price"

# Fake per-model prices per 1M tokens: (input, cached_input, output). Cache writes cost
# input + 1; audio costs 4x text. Models not listed get DEFAULT_MODEL_PRICES.
MODEL_PRICES = {
    "gemini-2.5-flash-lite": ("1", "0.5", "2"),
    "gemini-2.5-flash": ("2", "1", "5"),
    "gemini-2.5-pro": ("5", "2", "10"),
    "gemini-3.8-flash": ("3", "1", "6"),
    "claude-sonnet-5-5": ("4", "1", "20"),
    "llama-4-maverick": ("1", "0.5", "3"),
}
DEFAULT_MODEL_PRICES = ("3", "1", "6")
TIER_FACTOR = {"standard": Decimal(1), "priority": Decimal(2), "flex_batch": Decimal("0.5")}

# (id regex, fake price, fake unit_size or None, fake free-tier quantity or None)
FLAT: list[tuple[str, str, int | None, str | None]] = [
    (r"gcp\.embeddings\..*", "1", None, None),
    (r"gcp\.rag_engine\..*\.retrieval_query", "1", None, None),
    (r"gcp\.rag_engine\..*\.index_storage", "1", None, None),
    (r"gcp\.vector_search\..*\.index_storage", "1", None, None),
    (r"gcp\.vector_search\..*\.node_hour", "1", None, None),
    (r"gcp\.vector_search\..*\.query", "1", None, None),
    (r"gcp\.agent_search\.global\.query", "2", None, None),
    (r"gcp\.agent_search\.global\.index_storage", "5", None, None),
    (r"gcp\.grounding\.google_search\.query", "10", None, "1000"),
    (r"gcp\.grounding\.enterprise_web\.query", "10", None, None),
    (r"gcp\.grounding\.own_data\.prompt", "2", None, None),
    (r"gcp\.bigquery\..*\.on_demand_scan", "5", None, "1"),
    (r"gcp\.bigquery\..*\.slot_hour\.standard", "1", None, None),
    (r"gcp\.bigquery\..*\.slot_hour\.enterprise", "2", None, None),
    (r"gcp\.bigquery\..*\.storage\.active\.logical", "2", None, "10"),
    (r"gcp\.bigquery\..*\.storage\.long_term\.logical", "1", None, None),
    (r"gcp\.bigquery\..*\.storage\.active\.physical", "5", None, "10"),
    (r"gcp\.bigquery\..*\.storage\.long_term\.physical", "2", None, None),
    (r"gcp\.bigquery\..*\.streaming_insert", "1", None, None),
    (r"gcp\.bigquery\..*\.storage_write_api", "1", None, "2"),
    (r"gcp\.gcs\..*\.storage\.standard", "5", None, "5"),
    (r"gcp\.gcs\..*\.storage\.nearline", "2", None, None),
    (r"gcp\.gcs\..*\.storage\.coldline", "1", None, None),
    (r"gcp\.gcs\..*\.storage\.archive", "0.5", None, None),
    (r"gcp\.looker_studio_pro\.seat", "10", None, None),
    (r"gcp\.agent_engine\..*\.vcpu_hour", "1", None, "50"),
    (r"gcp\.agent_engine\..*\.gib_hour", "1", None, "100"),
    (r"gcp\.agent_engine\..*\.session_event", "1", 1000, None),
    (r"gcp\.agent_engine\..*\.memory_retrieval", "1", 1000, None),
    (r"gcp\.agent_engine\..*\.memory_write", "2", 1000, None),
    (r"gcp\.agent_engine\..*\.memory_storage", "1", None, None),
    (r"gcp\.cloud_run\..*\.vcpu_second\.request_based", "1", 3600, "180000"),
    (r"gcp\.cloud_run\..*\.gib_second\.request_based", "1", 3600, "360000"),
    (r"gcp\.cloud_run\..*\.vcpu_second\.instance_based", "1", 3600, None),
    (r"gcp\.cloud_run\..*\.gib_second\.instance_based", "1", 3600, None),
    (r"gcp\.cloud_run\..*\.requests", "1", None, "2000000"),
    (r"gcp\.gke_autopilot\..*\.vcpu_hour", "1", None, None),
    (r"gcp\.gke_autopilot\..*\.gib_hour", "1", None, None),
    (r"gcp\.gke\.cluster_management_hour", "1", None, "500"),
    (r"gcp\.network\..*\.lb_forwarding_rule_hour", "1", None, None),
    (r"gcp\.network\..*\.lb_data_processed", "1", None, None),
    (r"gcp\.api_gateway\.calls", "2", None, "2000000"),
    (r"gcp\.cloud_armor\.policy_month", "5", None, None),
    (r"gcp\.cloud_armor\.rule_month", "1", None, None),
    (r"gcp\.cloud_armor\.requests", "1", None, None),
    (r"gcp\.network\..*\.vpn_tunnel_hour", "1", None, None),
    (r"gcp\.network\..*\.vpn_egress", "1", None, None),
    (r"gcp\.network\..*\.interconnect_attachment_hour", "1", None, None),
    (r"gcp\.network\..*\.interconnect_egress", "1", None, None),
    (r"gcp\.network\..*\.nat_gateway_hour", "1", None, None),
    (r"gcp\.network\..*\.nat_data_processed", "1", None, None),
    (r"gcp\.cloud_dns\.zone_month", "1", None, None),
    (r"gcp\.cloud_dns\.queries", "1", None, None),
    (r"gcp\.network\..*\.psc_endpoint_hour", "1", None, None),
    (r"gcp\.network\..*\.psc_data_processed", "1", None, None),
    (r"gcp\.network\..*\.egress\.intra_region", "1", None, None),
    (r"gcp\.network\..*\.egress\.inter_region", "2", None, None),
    (r"gcp\.cloud_logging\.ingest", "1", None, "50"),
    (r"gcp\.cloud_trace\.spans", "1", None, "2000000"),
    (r"gcp\.cloud_monitoring\.metric_ingest", "1", None, "150"),
    (r"gcp\.model_armor\.tokens", "1", None, "2000000"),
]

# The fixture's tiered rate: internet egress (GiB).
EGRESS_TIERS = [
    {"from": "0", "to": "10", "price_usd": "10"},
    {"from": "10", "to": "100", "price_usd": "5"},
    {"from": "100", "to": None, "price_usd": "1"},
]

CATALOG = [
    ("TEST-PUBSUB-0001", "Pub/Sub", "Message Delivery Basic", "GiB", "1", ["global"], None),
    (
        "TEST-PUBSUB-0002",
        "Pub/Sub",
        "Topic message backlog storage",
        "GiB_month",
        "1",
        ["global"],
        None,
    ),
    (
        "TEST-SQL-0001",
        "Cloud SQL",
        "Cloud SQL for PostgreSQL: Zonal - vCPU in us-central1",
        "vcpu_hours",
        "2",
        ["us-central1"],
        None,
    ),
    (
        "TEST-SECRET-0001",
        "Secret Manager",
        "Secret version replica storage",
        "versions",
        "1",
        ["global"],
        None,
    ),
    (
        "TEST-FIRESTORE-0001",
        "Cloud Firestore",
        "Cloud Firestore Read Ops",
        "operations",
        None,
        ["us-central1"],
        [
            {"from": "0", "to": "50000", "price_usd": "0"},
            {"from": "50000", "to": None, "price_usd": "1"},
        ],
    ),
]


def model_price(row: dict) -> str:
    prices = MODEL_PRICES.get(row["model"], DEFAULT_MODEL_PRICES)
    input_p, cached_p, output_p = (Decimal(p) for p in prices)
    if row["dimension"] == "cache_storage":
        return "1"
    base = {
        "input": input_p,
        "cached_input": cached_p,
        "cache_write": input_p + 1,
        "output": output_p,
        "input_audio": input_p * 4,
        "output_audio": output_p * 4,
    }[row["dimension"]]
    if row["context_band"].startswith("gt_"):
        base *= 2
    return str(base * TIER_FACTOR[row["tier"]])


def fake(row: dict) -> dict:
    row = dict(row)
    row.pop("prefer", None)
    row.pop("catalog_match", None)
    row["notes"] = TEST_ONLY
    row["verified_on"] = "2026-01-01"
    row["verified_by"] = "test-fixture"
    row["source_url"] = "https://example.invalid/test-only"
    # Nothing real carries over: no SKU, no tiers, no free tier unless a rule below sets one.
    row["sku_id"] = None
    row["tiers"] = None
    if row["family"] == "model_tokens":
        row["price_usd"] = model_price(row)
        return row
    if row["id"].endswith(".egress.internet"):
        row["price_usd"] = None
        row["tiers"] = EGRESS_TIERS
        row["free_tier"] = None
        return row
    for pattern, price, unit_size, free in FLAT:
        if re.fullmatch(pattern, row["id"]):
            row["price_usd"] = price
            if unit_size is not None:
                row["unit_size"] = unit_size
            if row.get("free_tier") and free is not None:
                row["free_tier"] = {**row["free_tier"], "quantity": free, "notes": TEST_ONLY}
            else:
                row["free_tier"] = None
            return row
    raise SystemExit(f"no fake price rule for {row['id']}")


def main() -> None:
    rows = []
    for path in sorted((ROOT / "rates" / "gcp").glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        if "rates" in data:
            rows.extend(fake(row) for row in data["rates"])

    # One dated change: same id, two rows split at a date.
    dns = next(r for r in rows if r["id"] == "gcp.cloud_dns.zone_month")
    rows.remove(dns)
    rows.append({**dns, "price_usd": "1", "effective_to": "2026-07-01"})
    rows.append({**dns, "price_usd": "2", "effective_from": "2026-07-01"})

    catalog = []
    for sku, service, description, unit, price, regions, tiers in CATALOG:
        catalog.append(
            {
                "id": f"gcp.catalog.{sku}",
                "provider": "gcp",
                "family": "extra",
                "product": service,
                "dimension": "usage",
                "unit": unit,
                "unit_size": 1,
                "price_usd": price,
                "tiers": tiers,
                "source_url": "https://example.invalid/test-only",
                "verified_on": "2026-01-01",
                "verified_by": "test-fixture",
                "notes": TEST_ONLY,
                "origin": "catalog",
                "sku_id": sku,
                "service": service,
                "description": description,
                "regions": regions,
            }
        )

    snapshot = {
        "snapshot_date": "2026-01-01",
        "provider": "gcp",
        "rates": sorted(rows, key=lambda r: (r["id"], r.get("effective_from") or "")),
        "catalog": catalog,
        "gaps": [],
    }
    OUT.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT} ({len(rows)} rates, {len(catalog)} catalog SKUs)")


if __name__ == "__main__":
    main()
