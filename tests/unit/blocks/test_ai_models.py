from decimal import Decimal

import pytest

from ai_cost_compass.pricing.store import RateNotFound
from ai_cost_compass.providers.gcp.blocks.ai_models import pending_warnings
from ai_cost_compass.resolve import UnknownOption

FLASH = "gcp.gemini.gemini-2.5-flash"


def ai(*advanced, **preset) -> dict:
    base = [
        {"item": "gemini.input_tokens_per_turn", "quantity": 1000},
        {"item": "gemini.output_tokens_per_turn", "quantity": 100},
        {"item": "gemini.cache_hit_share", "quantity": 0},
    ]
    return {"blocks": {"ai_models": {"preset": preset, "advanced": base + list(advanced)}}}


def test_no_cache(run) -> None:
    r = run("ai_models", ai())
    # 1,000 turns x 1,000 input tokens at 2 per 1M + 100,000 output tokens at 5 per 1M
    assert r.total() == Decimal("2.5")
    assert r.by_rate() == {
        f"{FLASH}.input.standard.global.le_200k": Decimal(2),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.5"),
    }


def test_half_cached(run) -> None:
    r = run("ai_models", ai({"item": "gemini.cache_hit_share", "quantity": 0.5}))
    assert r.by_rate() == {
        f"{FLASH}.input.standard.global.le_200k": Decimal(1),
        f"{FLASH}.cached_input.standard.global.le_200k": Decimal("0.5"),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.5"),
    }


def test_thinking_tokens_billed_as_output(run) -> None:
    r = run("ai_models", ai({"item": "gemini.thinking_tokens_per_turn", "quantity": 200}))
    # (100 + 200) x 1,000 = 300,000 output tokens at 5 per 1M
    assert r.by_rate()[f"{FLASH}.output.standard.global.le_200k"] == Decimal("1.5")


def test_long_context_share(run) -> None:
    r = run("ai_models", ai({"item": "gemini.long_context_share", "quantity": 0.1}))
    assert r.by_rate() == {
        f"{FLASH}.input.standard.global.le_200k": Decimal("1.8"),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.45"),
        f"{FLASH}.input.standard.global.gt_200k": Decimal("0.4"),
        f"{FLASH}.output.standard.global.gt_200k": Decimal("0.1"),
    }
    assert pending_warnings(r.resolved)[0].code == "long_context"
    assert pending_warnings(run("ai_models", ai()).resolved) == []


def test_batch_share_at_flex_batch(run) -> None:
    r = run("ai_models", ai({"item": "gemini.batch_share", "quantity": 0.5}))
    assert r.by_rate() == {
        f"{FLASH}.input.flex_batch.global.le_200k": Decimal("0.5"),
        f"{FLASH}.output.flex_batch.global.le_200k": Decimal("0.125"),
        f"{FLASH}.input.standard.global.le_200k": Decimal(1),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.25"),
    }


def test_flex_batch_tier_merges_lines(run) -> None:
    r = run(
        "ai_models",
        ai({"item": "gemini.batch_share", "quantity": 0.5}, tier="flex_batch"),
    )
    assert r.total() == Decimal("1.25")
    assert len(r.lines) == 2


def test_two_roles_with_different_models(run) -> None:
    r = run(
        "ai_models",
        ai(
            {
                "item": "gemini.role.router.share",
                "quantity": 1,
                "attributes": {"model": "gemini-flash-lite"},
            }
        ),
    )
    lite = "gcp.gemini.gemini-2.5-flash-lite"
    assert r.by_rate() == {
        f"{lite}.input.standard.global.le_200k": Decimal(1),
        f"{lite}.output.standard.global.le_200k": Decimal("0.2"),
        f"{FLASH}.input.standard.global.le_200k": Decimal(2),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.5"),
    }
    assert {line.item for line in r.lines} == {
        "gemini.router.input.uncached",
        "gemini.router.output",
        "gemini.input.uncached",
        "gemini.output",
    }


def test_pro_costs_more_than_flash(run) -> None:
    assert run("ai_models", ai(model="gemini-pro")).total() > run("ai_models", ai()).total()


def test_missing_regional_priority_rate_raises(run) -> None:
    regional = {"item": "gemini.endpoint", "attributes": {"value": "regional"}}
    # Regional Standard exists in the fixture ...
    standard = run("ai_models", ai(regional))
    assert f"{FLASH}.input.standard.us-central1.le_200k" in standard.rate_ids()
    assert standard.total() == Decimal("2.5")
    # ... regional Priority does not, and there is no fallback to global or Standard.
    priority = run("ai_models", ai(regional, tier="priority"))
    with pytest.raises(RateNotFound, match="priority.us-central1"):
        priority.priced()


def test_unknown_model_lists_snapshot_models(run) -> None:
    with pytest.raises(UnknownOption, match="gemini-2.5-pro"):
        run("ai_models", ai(model="gpt-unknown"))


def test_cache_storage_line(run) -> None:
    r = run("ai_models", ai({"item": "gemini.cache_storage_token_hours", "quantity": 3_000_000}))
    assert r.by_rate()[f"{FLASH}.cache_storage.standard.global.none"] == Decimal(3)
