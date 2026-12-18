from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_cost_compass.engine.compare import compare, deep_merge
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest, Variant

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "test_snapshot.json"
BASE = EstimateRequest.model_validate(
    {
        "as_of": "2026-12-17",
        "workload": {"conversations_per_day": 1000, "turns_per_conversation": 6},
        "blocks": {"ai_models": {"preset": {"caching": "none"}}},
    }
)


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


def variant(name: str, block: str, **preset) -> Variant:
    return Variant(name=name, overrides={"blocks": {block: {"preset": preset}}})


def one(store, v: Variant):
    result = compare(BASE, [v], store=store)
    return result.variants[0]


def test_deep_merge() -> None:
    base = {"a": {"b": 1, "c": [1, 2]}, "d": 1}
    assert deep_merge(base, {"a": {"c": [3]}, "e": 2}) == {"a": {"b": 1, "c": [3]}, "d": 1, "e": 2}
    assert base == {"a": {"b": 1, "c": [1, 2]}, "d": 1}


def test_flash_vs_pro(store) -> None:
    pro = one(store, variant("pro", "ai_models", model="gemini-pro"))
    assert pro.delta.likely > 0
    assert any(c.rate_id.startswith("gcp.gemini.gemini-2.5-pro") for c in pro.changed_lines)


def test_caching_none_vs_heavy(store) -> None:
    heavy = one(store, variant("heavy", "ai_models", caching="heavy"))
    assert heavy.delta.likely < 0


def test_agent_engine_vs_cloud_run(store) -> None:
    cloud_run = one(store, variant("cloud_run", "compute", runs_on="cloud_run"))
    assert cloud_run.delta.likely < 0


def test_on_demand_vs_standard_slots(store) -> None:
    slots = one(store, variant("slots", "data", bigquery_pricing="standard_slots"))
    assert slots.delta.likely > 0


def test_variant_equal_to_base(store) -> None:
    same = one(store, Variant(name="same", overrides={}))
    assert same.delta.low == same.delta.likely == same.delta.high == 0
    assert same.changed_lines == []


def test_ranking_is_ascending_and_stable(store) -> None:
    result = compare(
        BASE,
        [
            variant("pro", "ai_models", model="gemini-pro"),
            Variant(name="same-a", overrides={}),
            variant("lite", "ai_models", model="gemini-flash-lite"),
            Variant(name="same-b", overrides={}),
        ],
        store=store,
    )
    names = [v.name for v in result.variants]
    assert names == ["lite", "same-a", "same-b", "pro"]
    assert [v.rank for v in result.variants] == [1, 2, 3, 4]
    likely = [v.monthly.likely for v in result.variants]
    assert likely == sorted(likely)
    assert result.base.name == "base" and result.base.delta.likely == 0


def test_lists_replace_in_overrides(store) -> None:
    body = BASE.model_dump(mode="json", exclude_unset=True)
    body["blocks"]["data"] = {"advanced": [{"item": "gcs.standard_gb", "quantity": 100}]}
    base = EstimateRequest.model_validate(body)
    v = Variant(name="no-gcs", overrides={"blocks": {"data": {"advanced": []}}})
    result = compare(base, [v], store=store)
    assert result.variants[0].delta.likely < 0


def test_variant_count_and_names_are_checked(store) -> None:
    with pytest.raises(ValidationError):
        compare(BASE, [], store=store)
    with pytest.raises(ValidationError):
        compare(BASE, [Variant(name=f"v{i}") for i in range(7)], store=store)
    with pytest.raises(ValidationError, match="unique"):
        compare(BASE, [Variant(name="a"), Variant(name="a")], store=store)
