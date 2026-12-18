"""Catalog matching with unit conversion, free tiers, and writing prices back to rate files."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml

from ai_cost_compass.envfile import load_env_file
from ai_cost_compass.pricing.build import build_snapshot, catalog_update
from ai_cost_compass.pricing.models import PriceTier, RateRecord
from ai_cost_compass.pricing.refresh import apply_catalog

DAY = date(2026, 12, 17)


def sku(sku_id: str, description: str, unit: str, price=None, tiers=None) -> RateRecord:
    return RateRecord(
        id=f"gcp.catalog.{sku_id}",
        family="extra",
        product="Thing",
        dimension="usage",
        unit=unit,
        price_usd=price,
        tiers=[PriceTier.model_validate(t) for t in tiers] if tiers else None,
        origin="catalog",
        sku_id=sku_id,
        service="Thing",
        description=description,
        verified_on=DAY,
        verified_by="cloud-billing-catalog",
        source_url="https://cloudbilling.googleapis.com/v1/services/X/skus",
    )


def curated(**kw) -> dict:
    base = {
        "id": "gcp.thing",
        "family": "data",
        "product": "Thing",
        "dimension": "usage",
        "unit": "tokens",
        "unit_size": "1000000",
        "price_usd": None,
        "source_url": "https://cloud.google.com/thing",
        "notes": "TODO",
        "prefer": "catalog",
        "catalog_match": {"service": "Thing", "description": "^Thing$", "unit": "count"},
    }
    return {**base, **kw}


def test_per_token_sku_becomes_per_million_price() -> None:
    row = RateRecord.model_validate(curated())
    update = catalog_update(row, sku("S1", "Thing", "count", price="3E-7"))
    assert update["price_usd"] == Decimal("0.3")
    assert update["sku_id"] == "S1"


def test_per_unit_converts_mib_sku_to_gib_row() -> None:
    row = RateRecord.model_validate(
        curated(
            unit="GiB",
            unit_size="1",
            catalog_match={
                "service": "Thing",
                "description": "^T",
                "unit": "MiB",
                "per_unit": "1024",
            },
        )
    )
    update = catalog_update(row, sku("S2", "Thing", "MiB", price="0.00005"))
    assert update["price_usd"] == Decimal("0.0512")


def test_free_first_tier_becomes_free_tier_and_tiers_shift() -> None:
    row = RateRecord.model_validate(
        curated(
            unit="MiB",
            unit_size="1",
            free_tier={"quantity": None, "unit": "MiB"},
            catalog_match={"service": "Thing", "description": "^T"},
        )
    )
    tiers = [
        {"from": 0, "to": 150, "price_usd": "0"},
        {"from": 150, "to": 100000, "price_usd": "0.258"},
        {"from": 100000, "to": None, "price_usd": "0.151"},
    ]
    update = catalog_update(row, sku("S3", "Thing", "MiB", tiers=tiers))
    assert update["free_tier"].quantity == Decimal(150)
    assert update["price_usd"] is None
    assert [(t.start, t.end, t.price_usd) for t in update["tiers"]] == [
        (Decimal(0), Decimal(99850), Decimal("0.258")),
        (Decimal(99850), None, Decimal("0.151")),
    ]


def test_free_tier_then_one_price_is_a_flat_price() -> None:
    row = RateRecord.model_validate(
        curated(unit="requests", catalog_match=None)
        | {"catalog_match": {"service": "Thing", "description": "^T", "unit": "count"}}
    )
    tiers = [{"from": 0, "to": 2000000, "price_usd": "0"}, {"from": 2000000, "price_usd": "4E-7"}]
    update = catalog_update(row, sku("S4", "Thing", "count", tiers=tiers))
    assert update["price_usd"] == Decimal("0.4")
    assert update["tiers"] is None
    assert update["free_tier"].quantity == Decimal(2000000)


def test_wrong_unit_is_refused() -> None:
    row = RateRecord.model_validate(curated())
    assert "expected count" in catalog_update(row, sku("S5", "Thing", "hours", price="1"))


def write(tmp_path: Path, rows: list[dict]) -> Path:
    head = "# Curated rates: test file.\n"
    (tmp_path / "x.yaml").write_text(head + yaml.safe_dump({"rates": rows}, sort_keys=False))
    (tmp_path / "catalog_services.yaml").write_text("services: []\n")
    return tmp_path


def test_apply_catalog_writes_prices_and_keeps_the_header(tmp_path: Path) -> None:
    rates = write(tmp_path, [curated()])
    changes, notes = apply_catalog(rates, [sku("S1", "Thing", "count", price="3E-7")])
    assert [c.rate_id for c in changes] == ["gcp.thing"] and notes == []
    text = (rates / "x.yaml").read_text()
    assert text.startswith("# Curated rates: test file.\n")
    raw = yaml.safe_load(text)["rates"][0]
    assert raw["price_usd"] == "0.3"
    assert raw["sku_id"] == "S1"
    assert raw["verified_by"] == "cloud-billing-catalog"
    # the strict build now passes offline from the file alone
    snapshot, _ = build_snapshot(rates, snapshot_date=DAY, reprice=False)
    assert snapshot.rates[0].price_usd == Decimal("0.3") and snapshot.gaps == []


def test_unchanged_price_keeps_the_old_stamp(tmp_path: Path) -> None:
    rates = write(tmp_path, [curated()])
    apply_catalog(rates, [sku("S1", "Thing", "count", price="3E-7")])
    later = sku("S1", "Thing", "count", price="3E-7").model_copy(
        update={"verified_on": date(2027, 1, 5)}
    )
    changes, _ = apply_catalog(rates, [later])
    assert changes == []
    raw = yaml.safe_load((rates / "x.yaml").read_text())["rates"][0]
    assert raw["verified_on"] == DAY


def test_repriced_sku_is_reported(tmp_path: Path) -> None:
    rates = write(tmp_path, [curated()])
    apply_catalog(rates, [sku("S1", "Thing", "count", price="3E-7")])
    changes, _ = apply_catalog(rates, [sku("S1", "Thing", "count", price="4E-7")])
    assert [(c.old, c.new) for c in changes] == [("0.3", "0.4")]


def test_no_match_leaves_the_file_alone(tmp_path: Path) -> None:
    rates = write(tmp_path, [curated()])
    before = (rates / "x.yaml").read_text()
    changes, notes = apply_catalog(rates, [sku("S9", "Other", "count", price="1")])
    assert changes == [] and "found 0 SKUs" in notes[0]
    assert (rates / "x.yaml").read_text() == before


def test_env_file_sets_only_missing_keys(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text("# comment\nA_KEY='from-file'\nexport B_KEY=b\nC_KEY=file\n\nnot a line\n")
    monkeypatch.delenv("A_KEY", raising=False)
    monkeypatch.delenv("B_KEY", raising=False)
    monkeypatch.setenv("C_KEY", "from-env")
    assert load_env_file(env) == ["A_KEY", "B_KEY"]
    import os

    assert os.environ["A_KEY"] == "from-file"
    assert os.environ["B_KEY"] == "b"
    assert os.environ["C_KEY"] == "from-env"
    assert load_env_file(tmp_path / "missing.env") == []


def test_uncovered_models_names_new_catalog_models() -> None:
    from ai_cost_compass.pricing.catalog import ModelSkus
    from ai_cost_compass.pricing.refresh import uncovered_models

    spec = ModelSkus(
        service="Thing",
        patterns=[r"^Model (?P<model>\w+ \d) (?:Input|Output)"],
        ignore=[r"Old"],
    )
    catalog = [
        sku("S1", "Model Alpha 1 Input", "count", "0.000001"),
        sku("S2", "Model Alpha 1 Output", "count", "0.000002"),
        sku("S3", "Model Beta 2 Input", "count", "0.000001"),
        sku("S4", "Model Old 1 Input", "count", "0.000001"),
        sku("S5", "Storage", "count", "1"),
    ]
    row = RateRecord.model_validate(
        curated(catalog_match={"service": "Thing", "description": "^Model Alpha 1 Input$"})
    )
    # Alpha is priced (one of its SKUs is matched); Old is ignored; Beta is new.
    assert uncovered_models(catalog, [row], spec) == ["Beta 2"]
