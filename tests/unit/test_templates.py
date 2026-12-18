"""Every use-case template prices on the bundled snapshot with no unpriced lines, and runs
through compare_models (T44)."""

import pytest

from ai_cost_compass.engine.compare_models import compare_models
from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.options import template_names
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest

NAMES = template_names("gcp")


@pytest.fixture(scope="module")
def snapshot():
    return load_snapshot()


@pytest.mark.parametrize("name", NAMES)
def test_template_estimates_with_every_line_priced(snapshot, name) -> None:
    request = EstimateRequest.model_validate({"workload": {"template": name}})
    result = estimate(request, store=snapshot)
    assert result.summary.unpriced_lines == 0, name
    assert result.summary.monthly.likely > 0
    assert result.assumptions, name


@pytest.mark.parametrize("name", NAMES)
def test_template_runs_through_compare_models(snapshot, name) -> None:
    request = EstimateRequest.model_validate({"workload": {"template": name}})
    result = compare_models(request, store=snapshot)
    assert result.rows, name
    # The template's own model is the one the others are measured against, and it prices.
    assert result.first_model in {row.model for row in result.rows}
    assert all(row.unpriced_lines == 0 for row in result.rows), name


def test_voice_agent_bills_speech_as_audio_tokens(snapshot) -> None:
    request = EstimateRequest.model_validate({"workload": {"template": "voice_agent"}})
    lines = estimate(request, store=snapshot).lines
    rate_ids = {line.rate_id for line in lines}
    assert any(".input_audio." in rate for rate in rate_ids)
    assert any(".output_audio." in rate for rate in rate_ids)
    # Speech is the answer: no text output line costs anything.
    assert all(".output." not in line.rate_id or line.cost.likely == 0 for line in lines)
    assert all("gemini-3.8-live" in rate for rate in rate_ids if ".model." in rate)
