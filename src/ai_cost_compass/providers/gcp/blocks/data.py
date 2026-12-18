"""Data and analytics block (docs/COST_MODEL.md section 3.3)."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.providers.gcp.blocks._common import LineBuilder, q
from ai_cost_compass.resolve import ResolvedRequest, hours_per_month

BLOCK = "data"
EDITIONS = {"standard_slots": "standard", "enterprise_slots": "enterprise"}
GCS_CLASSES = ("standard", "nearline", "coldline", "archive")


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> list[BillableLine]:
    b = LineBuilder(resolved, BLOCK)
    pricing = resolved.presets[BLOCK]["bigquery_pricing"]

    if pricing == "on_demand":
        b.add(
            "bigquery.on_demand_scan",
            "BigQuery on-demand bytes scanned",
            "bigquery.on_demand_scan",
            q(values, "bigquery.scanned_tb_per_month"),
            "TiB",
            source_item="bigquery.scanned_tb_per_month",
        )
    elif pricing in EDITIONS:
        edition = EDITIONS[pricing]
        baseline_hours = q(values, "bigquery.slots.baseline") * hours_per_month(values)
        autoscale_hours = (
            q(values, "bigquery.slots.autoscale_max")
            * q(values, "bigquery.slots.autoscale_avg_share")
            * q(values, "bigquery.slots.hours_per_month")
        )
        b.add(
            f"bigquery.slots.{edition}.baseline",
            f"BigQuery {edition.title()} edition baseline slot-hours",
            f"bigquery.slots.{edition}",
            baseline_hours,
            "slot_hours",
            source_item="bigquery.slots.baseline",
        )
        b.add(
            f"bigquery.slots.{edition}.autoscale",
            f"BigQuery {edition.title()} edition autoscale slot-hours",
            f"bigquery.slots.{edition}",
            autoscale_hours,
            "slot_hours",
            source_item="bigquery.slots.autoscale_max",
        )

    billing_model = resolved.choices["bigquery.storage.billing_model"]
    for storage_class, item in (
        ("active", "bigquery.storage.active_gb"),
        ("long_term", "bigquery.storage.long_term_gb"),
    ):
        b.add(
            f"bigquery.storage.{storage_class}",
            f"BigQuery {storage_class.replace('_', '-')} storage ({billing_model})",
            "bigquery.storage",
            q(values, item),
            "GiB_month",
            source_item=item,
            storage_class=storage_class,
            billing_model=billing_model,
        )
    b.add(
        "bigquery.streaming",
        "BigQuery streaming inserts",
        "bigquery.streaming",
        q(values, "bigquery.streaming_gb"),
        "GiB",
    )
    b.add(
        "bigquery.storage_write",
        "BigQuery Storage Write API ingestion",
        "bigquery.storage_write",
        q(values, "bigquery.storage_write_gb"),
        "GiB",
    )
    for storage_class in GCS_CLASSES:
        item = f"gcs.{storage_class}_gb"
        b.add(
            item,
            f"Cloud Storage {storage_class.title()} class",
            "gcs.storage",
            q(values, item),
            "GiB_month",
            storage_class=storage_class,
        )
    # Looker Studio is free and has no line; Looker Studio Pro is priced per seat.
    b.add(
        "looker_studio_pro.seats",
        "Looker Studio Pro seats",
        "looker_studio_pro.seats",
        q(values, "looker_studio_pro.seats"),
        "seats",
    )
    return b.lines()
