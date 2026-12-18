from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from ai_cost_compass.pricing.build import StrictBuildError, build_snapshot
from ai_cost_compass.pricing.models import RateRecord

ROOT = Path(__file__).parents[2]
DAY = date(2026, 12, 17)


def write_rates(tmp_path: Path, rows: list[dict]) -> Path:
    (tmp_path / "x.yaml").write_text(yaml.safe_dump({"rates": rows}))
    (tmp_path / "catalog_services.yaml").write_text("services: []\n")
    return tmp_path


def row(**kw) -> dict:
    base = {
        "id": "gcp.thing",
        "family": "data",
        "product": "Thing",
        "dimension": "gib_month",
        "unit": "GiB_month",
        "price_usd": None,
        "source_url": "https://cloud.google.com/thing",
        "notes": "TODO",
    }
    return {**base, **kw}


def test_strict_fails_on_null_row(tmp_path: Path) -> None:
    rates = write_rates(tmp_path, [row()])
    with pytest.raises(StrictBuildError) as err:
        build_snapshot(rates, snapshot_date=DAY)
    assert "gcp.thing: price is null" in str(err.value)


def test_strict_fails_on_unverified_price(tmp_path: Path) -> None:
    rates = write_rates(tmp_path, [row(price_usd="1")])
    with pytest.raises(StrictBuildError, match="not verified"):
        build_snapshot(rates, snapshot_date=DAY)


def test_strict_passes_when_verified(tmp_path: Path) -> None:
    rates = write_rates(
        tmp_path, [row(price_usd="1", verified_on="2026-12-01", verified_by="ravi")]
    )
    snapshot, _ = build_snapshot(rates, snapshot_date=DAY)
    assert snapshot.gaps == []
    assert snapshot.rates[0].price_usd == Decimal(1)


def test_allow_unpriced_keeps_rows_and_lists_gaps(tmp_path: Path) -> None:
    rates = write_rates(tmp_path, [row(id="gcp.b"), row(id="gcp.a")])
    snapshot, _ = build_snapshot(rates, snapshot_date=DAY, strict=False)
    assert [r.id for r in snapshot.rates] == ["gcp.a", "gcp.b"]  # sorted
    assert snapshot.gaps == ["gcp.b: price is null", "gcp.a: price is null"]
    assert snapshot.snapshot_date == DAY


def test_prefer_catalog_prices_from_unique_sku(tmp_path: Path) -> None:
    rates = write_rates(
        tmp_path,
        [
            row(
                prefer="catalog",
                catalog_match={"service": "Thing", "description": "^Thing storage$"},
            )
        ],
    )
    sku = RateRecord(
        id="gcp.catalog.SKU1",
        family="extra",
        product="Thing",
        dimension="usage",
        unit="GiB_month",
        price_usd=Decimal("0.02"),
        origin="catalog",
        sku_id="SKU1",
        service="Thing",
        description="Thing storage",
        verified_on=DAY,
        verified_by="cloud-billing-catalog",
        source_url="https://cloudbilling.googleapis.com/v1/services/X/skus",
    )
    snapshot, notes = build_snapshot(rates, catalog=[sku], snapshot_date=DAY)
    priced = snapshot.rates[0]
    assert priced.price_usd == Decimal("0.02")
    assert priced.sku_id == "SKU1"
    assert priced.origin == "curated"
    assert snapshot.catalog == [sku]
    assert notes == []


def test_real_curated_files_build_with_allow_unpriced() -> None:
    snapshot, _ = build_snapshot(ROOT / "rates" / "gcp", snapshot_date=DAY, strict=False)
    assert len(snapshot.rates) > 100
    assert snapshot.gaps
    with pytest.raises(StrictBuildError):
        build_snapshot(ROOT / "rates" / "gcp", snapshot_date=DAY)


def test_offline_build_carries_the_catalog_over(tmp_path: Path) -> None:
    import subprocess
    import sys

    out = tmp_path / "snapshot.json"
    bundled = ROOT / "src" / "ai_cost_compass" / "data" / "snapshot.json"
    out.write_bytes(bundled.read_bytes())
    cmd = [sys.executable, str(ROOT / "scripts" / "build_snapshot.py"), "--offline"]
    cmd += ["--allow-unpriced", "--out", str(out), "--date", "2026-12-17"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert "carried over" in proc.stdout
    from ai_cost_compass.pricing.store import read_snapshot

    assert len(read_snapshot(out).catalog) == len(read_snapshot(bundled).catalog) > 0
