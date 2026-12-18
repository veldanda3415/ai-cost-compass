"""The tier rule, on TEST ONLY fixture prices (tests/fixtures/build_test_snapshot.py)."""

from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.model_tiers import (
    UnknownModel,
    list_price,
    model_tiers,
    resolve_model_name,
)
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.resolve import UnknownOption

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


def picks(store, family: str) -> dict[str, str]:
    return {p.tier: p.model for p in model_tiers(store)[family]}


def test_list_price_is_short_context_standard_global(store) -> None:
    # Fixture Sonnet: input 4 + output 20 per 1M; the long band (doubled) is not used.
    assert list_price(store, "claude-sonnet-5-5") == Decimal(24)
    assert list_price(store, "gemini-2.5-flash") == Decimal(7)
    assert list_price(store, "no-such-model") is None


def test_ranked_by_price_with_ties_to_newer_version_then_id(store) -> None:
    # Sonnet 24 is the most expensive. Opus, Haiku (5.5) and Fable (5.2) all cost 9: the 5.5
    # models come first, Haiku before Opus by id. Four models: medium is the cheaper middle one.
    assert picks(store, "anthropic") == {
        "high": "claude-sonnet-5-5",
        "medium": "claude-opus-5-5",
        "low": "claude-fable-5-2",
    }


def test_only_the_newest_version_of_a_line_counts(store) -> None:
    google = picks(store, "google")
    # 2.5 Pro costs 15 but its line (flagship) has version 4 models; 2.5 Flash is replaced by
    # 3.8 Flash. Neither can be picked.
    assert "gemini-2.5-pro" not in google.values()
    assert "gemini-2.5-flash" not in google.values()


def test_two_and_one_model_families(store) -> None:
    assert set(picks(store, "gpt-oss")) == {"high", "low"}
    assert set(picks(store, "kimi")) == {"medium"}


def test_resolve_names(store) -> None:
    assert resolve_model_name("anthropic:high", store) == "claude-sonnet-5-5"
    assert resolve_model_name("claude-haiku", store) == "claude-haiku-5-5"
    assert resolve_model_name("gemini-4-neon", store) == "gemini-4-neon"
    with pytest.raises(UnknownModel, match="families"):
        resolve_model_name("acme:high", store)
    with pytest.raises(UnknownModel, match="offers medium"):
        resolve_model_name("kimi:high", store)
    with pytest.raises(UnknownOption, match="anthropic:medium"):
        resolve_model_name("gpt-unknown", store)


def test_real_snapshot_tiers_are_all_priced() -> None:
    """Every family in the bundled snapshot has a priced model for each tier it offers, and
    anthropic:medium resolves (T37 "Done when")."""
    real = load_snapshot()
    tiers = model_tiers(real)
    assert set(tiers) >= {"google", "anthropic", "openai", "llama", "gpt-oss", "deepseek"}
    for family_picks in tiers.values():
        for pick in family_picks:
            assert list_price(real, pick.model) == pick.list_price > 0
    assert resolve_model_name("anthropic:medium", real).startswith("claude-")
