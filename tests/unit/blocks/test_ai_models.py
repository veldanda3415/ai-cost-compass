from decimal import Decimal

import pytest

from ai_cost_compass.pricing.store import RateNotFound
from ai_cost_compass.providers.gcp.blocks.ai_models import pending_warnings
from ai_cost_compass.resolve import UnknownOption

FLASH = "gcp.model.gemini-2.5-flash"


def ai(*advanced, **preset) -> dict:
    base = [
        {"item": "model.input_tokens_per_turn", "quantity": 1000},
        {"item": "model.output_tokens_per_turn", "quantity": 100},
        {"item": "model.cache_hit_share", "quantity": 0},
    ]
    # Pin the model: the template default is a tier (google:medium) that moves with prices.
    preset = {"model": "gemini-flash", **preset}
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
    r = run("ai_models", ai({"item": "model.cache_hit_share", "quantity": 0.5}))
    assert r.by_rate() == {
        f"{FLASH}.input.standard.global.le_200k": Decimal(1),
        f"{FLASH}.cached_input.standard.global.le_200k": Decimal("0.5"),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.5"),
    }


def test_thinking_tokens_billed_as_output(run) -> None:
    r = run("ai_models", ai({"item": "model.thinking_tokens_per_turn", "quantity": 200}))
    # (100 + 200) x 1,000 = 300,000 output tokens at 5 per 1M
    assert r.by_rate()[f"{FLASH}.output.standard.global.le_200k"] == Decimal("1.5")


def test_long_context_share(run) -> None:
    r = run("ai_models", ai({"item": "model.long_context_share", "quantity": 0.1}))
    assert r.by_rate() == {
        f"{FLASH}.input.standard.global.le_200k": Decimal("1.8"),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.45"),
        f"{FLASH}.input.standard.global.gt_200k": Decimal("0.4"),
        f"{FLASH}.output.standard.global.gt_200k": Decimal("0.1"),
    }
    assert pending_warnings(r.resolved, r.store)[0].code == "long_context"
    assert pending_warnings(run("ai_models", ai()).resolved, r.store) == []


def test_batch_share_at_flex_batch(run) -> None:
    r = run("ai_models", ai({"item": "model.batch_share", "quantity": 0.5}))
    assert r.by_rate() == {
        f"{FLASH}.input.flex_batch.global.le_200k": Decimal("0.5"),
        f"{FLASH}.output.flex_batch.global.le_200k": Decimal("0.125"),
        f"{FLASH}.input.standard.global.le_200k": Decimal(1),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.25"),
    }


def test_flex_batch_tier_merges_lines(run) -> None:
    r = run(
        "ai_models",
        ai({"item": "model.batch_share", "quantity": 0.5}, tier="flex_batch"),
    )
    assert r.total() == Decimal("1.25")
    assert len(r.lines) == 2


def test_two_roles_with_different_models(run) -> None:
    r = run(
        "ai_models",
        ai(
            {
                "item": "model.role.router.share",
                "quantity": 1,
                "attributes": {"model": "gemini-flash-lite"},
            }
        ),
    )
    lite = "gcp.model.gemini-2.5-flash-lite"
    assert r.by_rate() == {
        f"{lite}.input.standard.global.le_200k": Decimal(1),
        f"{lite}.output.standard.global.le_200k": Decimal("0.2"),
        f"{FLASH}.input.standard.global.le_200k": Decimal(2),
        f"{FLASH}.output.standard.global.le_200k": Decimal("0.5"),
    }
    assert {line.item for line in r.lines} == {
        "model.router.input.uncached",
        "model.router.output",
        "model.input.uncached",
        "model.output",
    }


def test_pro_costs_more_than_flash(run) -> None:
    assert run("ai_models", ai(model="gemini-pro")).total() > run("ai_models", ai()).total()


def test_missing_regional_priority_rate_raises(run) -> None:
    regional = {"item": "model.endpoint", "attributes": {"value": "regional"}}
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
    r = run("ai_models", ai({"item": "model.cache_storage_token_hours", "quantity": 3_000_000}))
    assert r.by_rate()[f"{FLASH}.cache_storage.standard.global.none"] == Decimal(3)


# ---- partner and open models (T37), on TEST ONLY fixture prices

SONNET = "gcp.model.claude-sonnet-5-5"


def test_cache_write_share(run) -> None:
    # Fixture Sonnet: input 4, cached 1, cache write 5, output 20 per 1M (short context).
    r = run(
        "ai_models",
        ai(
            {"item": "model.cache_hit_share", "quantity": 0.5},
            {"item": "model.cache_write_share", "quantity": 0.2},
            model="claude-sonnet",
        ),
    )
    # 1M input tokens: 0.3M uncached x 4, 0.5M cached x 1, 0.2M written x 5; 0.1M output x 20
    assert r.by_rate() == {
        f"{SONNET}.input.standard.global.le_200k": Decimal("1.2"),
        f"{SONNET}.cached_input.standard.global.le_200k": Decimal("0.5"),
        f"{SONNET}.cache_write.standard.global.le_200k": Decimal(1),
        f"{SONNET}.output.standard.global.le_200k": Decimal(2),
    }


def test_cache_write_never_exceeds_the_uncached_share(run) -> None:
    r = run(
        "ai_models",
        ai(
            {"item": "model.cache_hit_share", "quantity": 0.8},
            {"item": "model.cache_write_share", "quantity": 0.5},
            model="claude-sonnet",
        ),
    )
    # write is capped at 1 - 0.8 = 0.2, so nothing is left uncached
    assert f"{SONNET}.input.standard.global.le_200k" not in r.by_rate()
    assert r.by_rate()[f"{SONNET}.cache_write.standard.global.le_200k"] == Decimal(1)


def test_missing_batch_rate_uses_the_same_models_standard_rate(run, store) -> None:
    model = "deepseek-v4.1-flash"  # standard tier only in the rate files
    r = run("ai_models", ai({"item": "model.batch_share", "quantity": 0.5}, model=model))
    assert r.rate_ids() == {
        f"gcp.model.{model}.input.standard.global.none",
        f"gcp.model.{model}.output.standard.global.none",
    }
    # Fixture default prices: input 3, output 6. Half the turns are batch, all at standard.
    assert r.total() == Decimal("3.6")
    [warning] = [w for w in pending_warnings(r.resolved, store) if w.code == "rate_fallback"]
    assert model in warning.message and "standard tier" in warning.message
    assert warning.items == ["model.batch_share"]


def test_missing_cache_price_uses_the_input_rate_and_warns(run, store) -> None:
    model = "llama-4-maverick"  # no cached-input price; fixture input 1, output 3
    r = run("ai_models", ai({"item": "model.cache_hit_share", "quantity": 0.5}, model="llama"))
    rid = f"gcp.model.{model}.input.standard.global.none"
    assert r.by_rate() == {
        rid: Decimal(1),
        f"gcp.model.{model}.output.standard.global.none": Decimal("0.3"),
    }
    assert {line.item for line in r.lines} == {
        "model.input.uncached",
        "model.input.cached",
        "model.output",
    }
    messages = [w.message for w in pending_warnings(r.resolved, store)]
    assert any("no cached-input price" in m for m in messages)
    # No warning when the request does not cache.
    plain = run("ai_models", ai(model="llama"))
    assert [w for w in pending_warnings(plain.resolved, store) if w.code == "rate_fallback"] == []


def test_model_without_context_bands_prices_one_band(run) -> None:
    r = run(
        "ai_models",
        ai({"item": "model.long_context_share", "quantity": 0.5}, model="deepseek-v4.1-flash"),
    )
    assert {rid.rsplit(".", 1)[1] for rid in r.rate_ids()} == {"none"}
    assert r.total() == Decimal("3.6")


def test_hundred_k_bands(run) -> None:
    # Haiku 5.5 changes price at 100K input tokens; fixture doubles the long-band price.
    r = run(
        "ai_models",
        ai({"item": "model.long_context_share", "quantity": 0.5}, model="claude-haiku"),
    )
    by_rate = r.by_rate()
    haiku = "gcp.model.claude-haiku-5-5"
    assert (
        by_rate[f"{haiku}.input.standard.global.gt_100k"]
        == 2 * by_rate[f"{haiku}.input.standard.global.le_100k"]
    )


def test_tier_name_resolves(run) -> None:
    r = run("ai_models", ai(model="anthropic:high"))
    assert {line.label.split(" ")[0] for line in r.lines} == {"claude-sonnet-5-5"}


def test_old_gemini_item_ids_still_resolve(run) -> None:
    r = run("ai_models", ai({"item": "gemini.cache_hit_share", "quantity": 0.5}))
    line = r.resolved.line("model.cache_hit_share")
    assert line is not None and line.likely == Decimal("0.5") and line.source == "user"
    assert r.resolved.line("gemini.cache_hit_share") is None


def test_partner_model_has_no_regional_rate(run) -> None:
    regional = {"item": "model.endpoint", "attributes": {"value": "regional"}}
    with pytest.raises(RateNotFound, match="claude-sonnet-5-5.input.standard.us-central1"):
        run("ai_models", ai(regional, model="claude-sonnet")).priced()


def test_audio_seconds_are_billed_as_audio_tokens(run) -> None:
    # 25 tokens a second. Fixture Live audio: input 12, output 24 per 1M (4x text).
    live = "gcp.model.gemini-3.8-live"
    r = run(
        "ai_models",
        ai(
            {"item": "model.endpoint", "attributes": {"value": "regional"}},
            {"item": "model.audio_input_seconds_per_turn", "quantity": 10},
            {"item": "model.audio_output_seconds_per_turn", "quantity": 4},
            model="google-live:medium",
        ),
    )
    by_rate = r.by_rate()
    # 1,000 turns x 10 s x 25 = 250,000 tokens at 12 per 1M
    assert by_rate[f"{live}.input_audio.standard.us-central1.none"] == Decimal(3)
    # 1,000 turns x 4 s x 25 = 100,000 tokens at 24 per 1M
    assert by_rate[f"{live}.output_audio.standard.us-central1.none"] == Decimal("2.4")
