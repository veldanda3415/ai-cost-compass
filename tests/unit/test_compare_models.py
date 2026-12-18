"""compare_models on TEST ONLY fixture rates."""

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_cost_compass.engine.compare import compare
from ai_cost_compass.engine.compare_models import compare_models, default_models, model_variant
from ai_cost_compass.model_tiers import tier_picks
from ai_cost_compass.pricing.store import RateNotFound, load_snapshot
from ai_cost_compass.request import CompareModelsRequest, EstimateRequest
from ai_cost_compass.resolve import UnknownOption

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"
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


def test_default_list_is_every_family_tier(store) -> None:
    result = compare_models(BASE, store=store)
    expected = default_models(BASE, store)
    # The request's own model first, then every tier of the families compared by default.
    assert expected[0] == "google:medium"
    picks = {f"{p.family}:{p.tier}" for p in tier_picks(store) if p.family != "google-live"}
    assert set(expected) == picks
    assert not any(name.startswith("google-live:") for name in expected)
    assert sorted(row.model for row in result.rows) == sorted(expected)
    assert len(result.rows) > 6  # the six-variant limit of compare does not apply
    assert result.first_model == "google:medium"
    assert result.quality_assessed is False and "quality" in result.quality_note


def test_rows_are_ranked_and_deltas_are_against_the_first_model(store) -> None:
    result = compare_models(BASE, ["claude-sonnet", "gemini-flash", "llama"], store=store)
    likely = [row.monthly.likely for row in result.rows]
    assert likely == sorted(likely)
    by_model = {row.model: row for row in result.rows}
    assert by_model["claude-sonnet"].delta.likely == Decimal("0.00")
    sonnet, flash = by_model["claude-sonnet"].monthly, by_model["gemini-flash"].monthly
    assert by_model["gemini-flash"].delta.likely == flash.likely - sonnet.likely
    assert by_model["claude-sonnet"].tiers == ["anthropic:high"]  # fixture prices
    assert by_model["gemini-flash"].model_id == "gemini-2.5-flash"


def test_each_row_equals_compare_with_the_same_variant(store) -> None:
    row = compare_models(BASE, ["llama"], store=store).rows[0]
    variant = compare(BASE, [model_variant("llama")], store=store).variants[0]
    assert row.monthly == variant.monthly


def test_per_turn_and_per_conversation(store) -> None:
    row = compare_models(BASE, ["gemini-flash"], store=store).rows[0]
    turns, conversations = Decimal(1000 * 6 * 30), Decimal(1000 * 30)
    exact = compare(BASE, [model_variant("gemini-flash")], store=store).variants[0].monthly
    assert abs(row.per_turn.likely - exact.likely / turns) < Decimal("0.0001")
    assert abs(row.per_conversation.likely - exact.likely / conversations) < Decimal("0.01")


REGIONAL = EstimateRequest.model_validate(
    {
        **BASE.model_dump(mode="json", exclude_unset=True),
        "blocks": {
            "ai_models": {
                "preset": {"caching": "none"},
                "advanced": [{"item": "model.endpoint", "attributes": {"value": "regional"}}],
            }
        },
    }
)


def test_models_that_cannot_be_priced_are_skipped(store) -> None:
    result = compare_models(REGIONAL, ["gemini-flash", "claude-sonnet"], store=store)
    assert [row.model for row in result.rows] == ["gemini-flash"]
    [skipped] = result.skipped
    assert skipped.model == "claude-sonnet" and "us-central1" in skipped.reason


def test_all_failing_raises_the_first_error(store) -> None:
    with pytest.raises(UnknownOption, match="acme"):
        compare_models(BASE, ["acme:high", "nope"], store=store)
    with pytest.raises(RateNotFound):
        compare_models(REGIONAL, ["claude-sonnet"], store=store)


def test_duplicate_models_are_refused() -> None:
    with pytest.raises(ValidationError, match="unique"):
        CompareModelsRequest(request=BASE, models=["llama", "llama"])
