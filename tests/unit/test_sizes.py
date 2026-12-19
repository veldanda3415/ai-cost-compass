"""Company sizes (workload.size): a layer between the template and the request."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.options import load_options
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import SIZE_NAMES, EstimateRequest
from ai_cost_compass.resolve import resolve

FIXTURE = Path(__file__).parents[1] / "fixtures" / "test_snapshot.json"


def req(workload: dict, blocks: dict | None = None) -> EstimateRequest:
    return EstimateRequest.model_validate(
        {"as_of": "2026-12-17", "workload": workload, "blocks": blocks or {}}
    )


def test_options_define_every_size() -> None:
    assert tuple(load_options("gcp").sizes) == SIZE_NAMES


def test_unknown_size_is_rejected() -> None:
    with pytest.raises(ValidationError):
        req({"template": "workflow_operator", "size": "huge"})


@pytest.mark.parametrize("size", SIZE_NAMES)
def test_size_sets_traffic_and_data(size: str) -> None:
    spec = load_options("gcp").sizes[size]
    resolved = resolve(req({"template": "workflow_operator", "size": size}))
    line = resolved.line("workload.conversations_per_day")
    assert line is not None and line.source == "preset"
    assert line.likely == spec.conversations_per_day.likely
    data = spec.blocks["data"]
    for dropdown, value in data.preset.items():
        assert resolved.presets["data"][dropdown] == value
    long_term = resolved.line("bigquery.storage.long_term_gb")
    assert long_term is not None and long_term.likely == data.advanced[0].quantity.likely
    # Turns stay the template's.
    turns = resolved.line("workload.turns_per_conversation")
    assert turns is not None and turns.likely == 12 and turns.source == "template"


def test_request_wins_over_size() -> None:
    resolved = resolve(
        req(
            {"template": "workflow_operator", "size": "large", "conversations_per_day": 50},
            {
                "data": {
                    "preset": {"scanned_per_month": "100gb"},
                    "advanced": [{"item": "bigquery.storage.long_term_gb", "quantity": 7}],
                }
            },
        )
    )
    assert resolved.line("workload.conversations_per_day").likely == 50
    assert resolved.presets["data"]["scanned_per_month"] == "100gb"
    assert resolved.presets["data"]["stored"] == "100tb"  # still the size's
    assert resolved.line("bigquery.storage.long_term_gb").likely == 7


def test_size_adds_no_warehouse_to_a_template_without_bigquery() -> None:
    resolved = resolve(req({"template": "coding_assistant", "size": "mid"}))
    assert resolved.presets["data"]["bigquery_pricing"] == "none"
    assert resolved.presets["data"]["stored"] == "100gb"  # the template's
    assert resolved.line("bigquery.storage.long_term_gb").likely == 0
    assert resolved.presets["network_ops"]["observability"] == "standard"


def test_size_keeps_estimated_network_overhead() -> None:
    plain = resolve(req({"template": "workflow_operator"}))
    sized = resolve(req({"template": "workflow_operator", "size": "mid"}))
    assert sized.at_defaults["network_ops"] == plain.at_defaults["network_ops"]


def test_sized_estimate_prices_fully_and_grows_with_size() -> None:
    store = load_snapshot()
    totals = []
    for size in SIZE_NAMES:
        result = estimate(req({"template": "workflow_operator", "size": size}), store=store)
        assert result.summary.unpriced_lines == 0
        assert result.summary.scope and "Google Cloud only" in result.summary.scope
        sentences = [a.sentence for a in result.assumptions]
        assert any(s.startswith(f"Company size: {size} ") for s in sentences)
        assert any("preset size = " + size in s for s in sentences)
        assert result.echo["request"]["workload"]["size"] == size
        totals.append(result.summary.monthly.likely)
    assert totals == sorted(totals) and len(set(totals)) == 3


def test_fixture_store_prices_sizes_too() -> None:
    result = estimate(req({"template": "workflow_operator", "size": "mid"}), load_snapshot(FIXTURE))
    assert result.summary.monthly.likely > 0
