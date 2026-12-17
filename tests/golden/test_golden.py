"""Google's worked pricing examples, priced against the bundled snapshot (see README.md)."""

from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.request import EstimateRequest

CASES = sorted((Path(__file__).parent / "cases").glob("*.yaml"))


def test_there_are_golden_cases() -> None:
    assert CASES


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_golden_case(path: Path) -> None:
    case = yaml.safe_load(path.read_text())
    for key in ("name", "source_url", "verified_on", "request"):
        assert key in case, f"{path.name} is missing {key}"
    assert case.get("expected_monthly_likely") is not None or case.get("expected_lines"), (
        f"{path.name} needs expected_monthly_likely or expected_lines"
    )
    request = EstimateRequest.model_validate(case["request"])
    if path.name.startswith("TODO_"):
        pytest.skip(f"{path.name}: placeholder until a worked example is copied in")
    result = estimate(request)
    if result.summary.unpriced_lines:
        pytest.skip(
            f"{path.name}: {result.summary.unpriced_lines} lines use unpriced rates; "
            "fill those rates first"
        )
    assert case["verified_on"], "a golden case needs verified_on"
    if case.get("expected_monthly_likely") is not None:
        assert result.summary.monthly.likely == Decimal(str(case["expected_monthly_likely"]))
    by_rate: dict[str, Decimal] = {}
    for line in result.lines:
        by_rate[line.rate_id] = by_rate.get(line.rate_id, Decimal(0)) + line.cost.likely
    for expected in case.get("expected_lines") or []:
        assert expected["rate_id"] in by_rate, f"no line uses {expected['rate_id']}"
        assert by_rate[expected["rate_id"]] == Decimal(str(expected["likely"])), expected["rate_id"]
