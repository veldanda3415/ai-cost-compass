import json
import re
from pathlib import Path

import pytest
import yaml

from ai_cost_compass.pricing.models import CuratedFile, RateRecord, Snapshot
from ai_cost_compass.providers import get_provider

ROOT = Path(__file__).parents[2]
CURATED = sorted((ROOT / "rates" / "gcp").glob("*.yaml"))
CURATED_NAMES = {"gemini", "grounding", "knowledge", "bigquery", "compute", "network", "operations"}
FIXTURE = ROOT / "tests" / "fixtures" / "test_snapshot.json"


def curated_rows() -> list[RateRecord]:
    rows: list[RateRecord] = []
    for path in CURATED:
        if path.stem in CURATED_NAMES:
            rows.extend(CuratedFile.model_validate(yaml.safe_load(path.read_text())).rates)
    return rows


def test_all_curated_files_present() -> None:
    assert {p.stem for p in CURATED} >= CURATED_NAMES


@pytest.mark.parametrize("path", [p for p in CURATED if p.stem in CURATED_NAMES], ids=str)
def test_curated_file_loads(path: Path) -> None:
    rows = CuratedFile.model_validate(yaml.safe_load(path.read_text())).rates
    assert rows


def test_curated_ids_unique_per_date() -> None:
    keys = [(r.id, r.effective_from) for r in curated_rows()]
    assert len(keys) == len(set(keys))


def test_every_rate_map_template_resolves() -> None:
    rows = curated_rows()
    ids = [r.id for r in rows if r.origin == "curated" or r.prefer == "catalog"]
    for block, items in get_provider("gcp").rate_map.items():
        for item, template in items.items():
            pattern = re.escape(template)
            pattern = re.sub(r"\\\{\w+\\\}", ".+?", pattern)
            assert any(re.fullmatch(pattern, rid) for rid in ids), f"{block}/{item}: {template}"


def test_every_curated_row_has_source_url() -> None:
    for row in curated_rows():
        assert row.source_url and row.source_url.startswith("https://"), row.id


def test_no_price_without_verification() -> None:
    for row in curated_rows():
        if row.price_usd is not None or (row.tiers and row.is_priced):
            assert row.verified_on is not None and row.verified_by, row.id


def test_unpriced_rows_say_why() -> None:
    for row in curated_rows():
        if not row.is_priced:
            assert row.notes and ("TODO" in row.notes or "Left null" in row.notes), row.id


def test_catalog_preferred_rows_have_a_match() -> None:
    for row in curated_rows():
        if row.prefer == "catalog":
            assert row.catalog_match is not None, row.id


def test_every_fixture_row_says_test_only() -> None:
    data = json.loads(FIXTURE.read_text())
    snapshot = Snapshot.model_validate(data)
    assert snapshot.snapshot_date.isoformat() == "2026-01-01"
    for row in snapshot.rates + snapshot.catalog:
        assert row.notes and "TEST ONLY" in row.notes, row.id
        if row.free_tier is not None:
            assert row.free_tier.notes and "TEST ONLY" in row.free_tier.notes, row.id


def test_fixture_covers_every_curated_id() -> None:
    fixture_ids = {r.id for r in Snapshot.model_validate_json(FIXTURE.read_text()).rates}
    assert {r.id for r in curated_rows()} <= fixture_ids


def test_fixture_has_dated_change_free_tiers_and_tiers() -> None:
    snapshot = Snapshot.model_validate_json(FIXTURE.read_text())
    dns = [r for r in snapshot.rates if r.id == "gcp.cloud_dns.zone_month"]
    assert len(dns) == 2
    assert any(r.tiers for r in snapshot.rates)
    assert any(r.free_tier and r.free_tier.quantity for r in snapshot.rates)
