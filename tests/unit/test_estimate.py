import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import jsonschema
import pytest

from ai_cost_compass.engine.estimate import estimate, estimate_full
from ai_cost_compass.engine.sources import pricing_sources
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "test_snapshot.json"
RESULT_SCHEMA = json.loads((ROOT / "schema" / "estimate-result.schema.json").read_text())
SMALL = {"conversations_per_day": 100, "turns_per_conversation": 1, "days_per_month": 10}


@pytest.fixture
def store():
    return load_snapshot(FIXTURE)


def rng(low, likely, high) -> dict:
    return {"low": low, "likely": likely, "high": high}


def request(body: dict) -> EstimateRequest:
    return EstimateRequest.model_validate({"as_of": "2026-12-17", **body})


def test_plain_numbers_give_equal_runs(store, pin_all) -> None:
    result = estimate(request({"workload": SMALL, "blocks": pin_all({})}), store=store)
    monthly = result.summary.monthly
    assert monthly.low == monthly.likely == monthly.high > 0
    for block in result.blocks:
        assert block.low == block.likely == block.high


def test_cache_share_high_lands_in_low_run(store) -> None:
    blocks = {
        "ai_models": {
            "advanced": [
                {"item": "gemini.input_tokens_per_turn", "quantity": 1000},
                {"item": "gemini.output_tokens_per_turn", "quantity": 0},
                {
                    "item": "gemini.cache_hit_share",
                    "quantity": {"low": 0, "likely": 0.5, "high": 0.9},
                },
            ]
        }
    }
    full = estimate_full(request({"workload": SMALL, "blocks": blocks}), store=store)
    assert full.runs["low"].values["gemini.cache_hit_share"] == Decimal("0.9")
    assert full.runs["high"].values["gemini.cache_hit_share"] == 0
    cached = next(line for line in full.result.lines if line.item == "gemini.input.cached")
    # 1,000 turns x 1,000 tokens x 0.9 cached in the low run; none in the high run
    assert cached.quantity.low == Decimal(900_000)
    assert cached.quantity.high == 0
    ai = next(b for b in full.result.blocks if b.block == "ai_models")
    assert ai.low < ai.likely < ai.high


def test_free_tier_applied_per_run_not_scaled(store) -> None:
    # Logging: 1 per GiB with 50 GiB free. low 40 (free), likely 60, high 100.
    blocks = {
        "network_ops": {
            "advanced": [
                {
                    "item": "ops.logging_ingest_gb",
                    "quantity": {"low": 40, "likely": 60, "high": 100},
                },
                {"item": "ops.trace_spans_millions", "quantity": 0},
                {"item": "ops.monitoring_metric_mib", "quantity": 0},
            ]
        }
    }
    result = estimate(request({"workload": SMALL, "blocks": blocks}), store=store)
    logging = next(line for line in result.lines if line.rate_id == "gcp.cloud_logging.ingest")
    assert (logging.cost.low, logging.cost.likely, logging.cost.high) == (0, 10, 50)
    assert (logging.free_tier_used.low, logging.free_tier_used.high) == (40, 50)


def test_summary_and_blocks(store) -> None:
    result = estimate(request({"workload": SMALL}), store=store)
    assert [b.block for b in result.blocks] == [
        "ai_models", "knowledge", "data", "compute", "network_ops", "extras",
    ]  # fmt: skip
    assert abs(sum(b.share_of_likely for b in result.blocks) - 1) < 0.001
    s = result.summary
    assert s.snapshot_date == date(2026, 1, 1)
    assert s.as_of == date(2026, 12, 17)
    assert s.currency == "USD"
    assert "List prices" in s.disclaimer
    # 1,000 conversations a month
    assert s.per_conversation.likely == (s.exact_monthly.likely / 1000).quantize(Decimal("0.01"))
    assert s.per_1000_conversations.likely == s.exact_monthly.likely.quantize(Decimal("0.01"))
    # The initial corpus embedding is one-time, outside the monthly total
    assert s.one_time_setup.likely > 0
    one_time = [line for line in result.lines if line.recurrence == "one_time"]
    assert [line.item for line in one_time] == ["knowledge.embedding.initial"]


def test_bundled_snapshot_prices_the_example() -> None:
    example = (ROOT / "examples" / "support_chatbot.json").read_text()
    result = estimate(EstimateRequest.model_validate_json(example))
    assert result.summary.unpriced_lines == 0
    assert result.summary.monthly.likely > 0
    assert "unpriced_rates" not in {w.code.value for w in result.warnings}
    jsonschema.validate(json.loads(result.model_dump_json()), RESULT_SCHEMA)


def test_unpriced_bundled_rate_warns_instead_of_failing() -> None:
    # text-embedding-005 is priced per character, so its per-token row stays null.
    data = json.loads((ROOT / "examples" / "support_chatbot.json").read_text())
    data["blocks"]["knowledge"].setdefault("advanced", []).append(
        {"item": "knowledge.embedding_model", "attributes": {"value": "text-embedding-005"}}
    )
    result = estimate(EstimateRequest.model_validate(data))
    assert result.summary.unpriced_lines > 0
    assert result.summary.monthly.likely > 0
    codes = {w.code.value for w in result.warnings}
    assert "unpriced_rates" in codes
    jsonschema.validate(json.loads(result.model_dump_json()), RESULT_SCHEMA)


def test_rate_changes_soon(store) -> None:
    blocks = {"network_ops": {"advanced": [{"item": "network.dns.zones", "quantity": 1}]}}
    soon = estimate(
        EstimateRequest.model_validate(
            {"as_of": "2026-05-01", "workload": SMALL, "blocks": blocks}
        ),
        store=store,
    )
    warning = next(w for w in soon.warnings if w.code.value == "rate_changes_soon")
    assert warning.rate_ids == ["gcp.cloud_dns.zone_month"]
    assert "2026-07-01" in warning.message
    later = estimate(request({"workload": SMALL, "blocks": blocks}), store=store)
    assert "rate_changes_soon" not in {w.code.value for w in later.warnings}


def test_echo_is_the_resolved_request(store) -> None:
    result = estimate(request({"workload": SMALL}), store=store)
    echoed = EstimateRequest.model_validate(result.echo["request"])
    assert echoed.blocks.compute.preset["runs_on"] == "agent_engine"
    assert result.echo["quantities"]


def test_pricing_sources() -> None:
    fixture = pricing_sources(load_snapshot(FIXTURE))
    assert fixture.unpriced_count == 0
    assert fixture.catalog_sku_count == 5
    assert fixture.counts_by_origin["catalog"] == 5
    bundled = pricing_sources()
    # A few rows stay null because Google publishes no price for them (rates/gcp notes say why).
    assert 0 < bundled.unpriced_count < 10
    assert bundled.gaps
    assert bundled.catalog_sku_count > 1000
    assert "https://cloud.google.com/bigquery/pricing" in bundled.source_pages
    assert bundled.counts_by_family["model_tokens"] > 0
