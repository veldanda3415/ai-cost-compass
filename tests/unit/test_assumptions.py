"""Plain-language assumptions (T43), on TEST ONLY fixture rates."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.engine.compare import compare
from ai_cost_compass.engine.compare_models import compare_models
from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest, Variant

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "test_snapshot.json"
EXAMPLE = EstimateRequest.model_validate(
    json.loads((ROOT / "examples" / "support_chatbot.json").read_text())
)


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


@pytest.fixture
def result(store):
    return estimate(EXAMPLE, store=store)


def by_item(result) -> dict:
    return {a.item: a for a in result.assumptions}


def line(result, item: str):
    return next(line for line in result.lines if line.item == item)


def test_workload_model_and_tier_come_first(result) -> None:
    items = [a.item for a in result.assumptions]
    assert items[:9] == [
        "workload.template",
        "workload.conversations_per_day",
        "workload.turns_per_conversation",
        "workload.days_per_month",
        "workload.region",
        "model.role.main.model",
        "ai_models.tier",
        "model.endpoint",
        "model.role.main.share",
    ]
    blocks = [a.block for a in result.assumptions[9:]]
    order = ["ai_models", "knowledge", "data", "compute", "network_ops", "extras"]
    assert blocks == sorted(blocks, key=order.index)


def test_sentences_are_built_from_values(result) -> None:
    a = by_item(result)
    assert a["workload.conversations_per_day"].sentence == (
        "Conversations per day: 2,000 conversations (set in the request)."
    )
    assert a["model.role.main.model"].sentence == (
        "Main model: gemini-2.5-flash (asked for as gemini-flash; set in the request)."
    )
    cache = a["model.cache_hit_share"]
    assert cache.source == "preset" and cache.preset == "caching = some"
    assert cache.sentence == (
        "Share of input tokens served from the context cache: 30% (10% to 50%; preset "
        "caching = some)."
    )


def test_values_match_the_lines_that_use_them(result) -> None:
    a = by_item(result)
    turns = Decimal(2000 * 6 * 30)
    tokens = a["model.input_tokens_per_turn"].value.likely
    cache = a["model.cache_hit_share"].value.likely
    assert line(result, "model.input.uncached").quantity.likely == turns * tokens * (1 - cache)
    assert line(result, "model.input.cached").quantity.likely == turns * tokens * cache
    output = a["model.output_tokens_per_turn"].value.likely
    thinking = a["model.thinking_tokens_per_turn"].value.likely
    assert line(result, "model.output").quantity.likely == turns * (output + thinking)
    assert line(result, "extras.0").quantity.likely == a["extras.0"].value.likely == 200


def test_zero_defaults_are_left_out_and_user_zeros_kept(store) -> None:
    items = by_item(estimate(EXAMPLE, store=store))
    assert "model.batch_share" not in items  # 0 by default: prices nothing
    assert "grounding.share_of_turns" not in items
    body = EXAMPLE.model_dump(mode="json", exclude_unset=True)
    body["blocks"]["ai_models"]["advanced"].append({"item": "model.batch_share", "quantity": 0})
    asked = by_item(estimate(EstimateRequest.model_validate(body), store=store))
    assert asked["model.batch_share"].source == "user"


def test_inputs_that_change_no_line_are_left_out(store) -> None:
    body = EXAMPLE.model_dump(mode="json", exclude_unset=True)
    body["blocks"]["knowledge"] = {"preset": {"retrieval": "none", "web_grounding": "off"}}
    items = by_item(estimate(EstimateRequest.model_validate(body), store=store))
    assert not [i for i in items if i.startswith("knowledge.")]


def test_compare_lists_shared_assumptions_once(store) -> None:
    variant = Variant(
        name="lite", overrides={"blocks": {"ai_models": {"preset": {"model": "gemini-flash-lite"}}}}
    )
    result = compare(EXAMPLE, [variant], store=store)
    assert result.assumptions == estimate(EXAMPLE, store=store).assumptions
    assert result.base.assumptions == []
    [changed] = result.variants[0].assumptions
    assert changed.item == "model.role.main.model" and changed.text == "gemini-2.5-flash-lite"


def test_compare_models_lists_shared_assumptions_once(store) -> None:
    result = compare_models(EXAMPLE, ["gemini-flash", "claude-sonnet"], store=store)
    shared = {a.item for a in result.assumptions}
    assert "workload.conversations_per_day" in shared
    assert "model.role.main.model" not in shared
    for row in result.rows:
        assert [a.item for a in row.assumptions] == ["model.role.main.model"]
        assert row.assumptions[0].text == row.model_id


def test_a_variant_that_turns_an_input_off_says_so(store) -> None:
    # Caching "none" sets the cache share to 0, which a plain estimate leaves out; next to a
    # base that caches, the variant must still list it.
    overrides = {"blocks": {"ai_models": {"preset": {"caching": "none"}}}}
    off = Variant(name="no-cache", overrides=overrides)
    result = compare(EXAMPLE, [off], store=store)
    [changed] = result.variants[0].assumptions
    assert changed.item == "model.cache_hit_share"
    assert changed.value is not None and changed.value.likely == 0
    assert changed.preset == "caching = none"
