"""The ADK eval files load with ADK's own loaders and make sense. No model is called."""

import importlib
import sys
from pathlib import Path

import pytest

pytest.importorskip("google.adk")

from google.adk.evaluation.agent_evaluator import AgentEvaluator  # noqa: E402
from google.adk.evaluation.custom_metric_evaluator import _get_metric_function  # noqa: E402
from google.adk.evaluation.eval_case import Invocation, get_all_tool_calls  # noqa: E402
from google.adk.evaluation.eval_config import get_eval_metrics_from_config  # noqa: E402
from google.adk.evaluation.evaluator import EvalStatus  # noqa: E402
from google.adk.evaluation.local_eval_sets_manager import load_eval_set_from_file  # noqa: E402

from ai_cost_compass.engine.compare import compare  # noqa: E402
from ai_cost_compass.engine.estimate import estimate  # noqa: E402
from ai_cost_compass.request import EstimateRequest, Variant  # noqa: E402

ROOT = Path(__file__).parents[2]
EVAL_DIR = ROOT / "agent" / "eval"
TEST_FILE = EVAL_DIR / "cost_architect.test.json"
sys.path.insert(0, str(ROOT / "agent"))
metrics = importlib.import_module("cost_architect.eval_metrics")


@pytest.fixture(scope="module")
def eval_set():
    return load_eval_set_from_file(str(TEST_FILE), "cost_architect")


def test_every_eval_file_loads() -> None:
    files = sorted(EVAL_DIR.glob("*.test.json"))
    assert files == [TEST_FILE]
    for path in files:
        loaded = load_eval_set_from_file(str(path), path.stem)
        assert loaded.eval_cases


def test_three_cases(eval_set) -> None:
    assert [c.eval_id for c in eval_set.eval_cases] == [
        "support_bot_bigquery",
        "research_analyst_1tb",
        "cheapest_design",
    ]


def test_trajectory_is_list_options_estimate_compare(eval_set) -> None:
    for case in eval_set.eval_cases:
        (turn,) = case.conversation
        names = [call.name for call in get_all_tool_calls(turn.intermediate_data)]
        assert names == ["list_options", "estimate", "compare"], case.eval_id


def estimate_request(case) -> dict:
    (turn,) = case.conversation
    calls = get_all_tool_calls(turn.intermediate_data)
    return next(call.args for call in calls if call.name == "estimate")["request"]


def test_key_request_fields(eval_set) -> None:
    by_id = {c.eval_id: estimate_request(c) for c in eval_set.eval_cases}
    support = by_id["support_bot_bigquery"]
    assert support["workload"]["template"] == "support_chatbot"
    assert support["workload"]["conversations_per_day"] == 2000
    assert support["blocks"]["knowledge"]["preset"]["retrieval"] == "rag_engine"
    assert support["blocks"]["data"]["preset"]["bigquery_pricing"] == "on_demand"
    research = by_id["research_analyst_1tb"]
    assert research["workload"]["template"] == "research_analyst"
    assert research["blocks"]["knowledge"]["preset"] == {
        "retrieval": "vector_search",
        "corpus_size": "1tb",
    }
    cheapest = by_id["cheapest_design"]
    assert cheapest["workload"]["conversations_per_day"] == 500


def test_expected_calls_are_valid_requests(eval_set) -> None:
    """Each expected estimate and compare call is a request the engine accepts."""
    for case in eval_set.eval_cases:
        (turn,) = case.conversation
        calls = {c.name: c.args for c in get_all_tool_calls(turn.intermediate_data)}
        request = EstimateRequest.model_validate(calls["estimate"]["request"])
        assert estimate(request).summary.currency == "USD"
        variants = [Variant.model_validate(v) for v in calls["compare"]["variants"]]
        assert 2 <= len(variants) <= 3
        compare(EstimateRequest.model_validate(calls["compare"]["request"]), variants)


def test_reference_replies_have_no_figures(eval_set) -> None:
    for case in eval_set.eval_cases:
        text = case.conversation[0].final_response.parts[0].text
        assert "$" not in text and not any(ch.isdigit() for ch in text)


def test_config_loads_and_metrics_resolve() -> None:
    config = AgentEvaluator.find_config_for_test_file(str(TEST_FILE))
    names = {m.metric_name for m in get_eval_metrics_from_config(config)}
    assert {"tool_trajectory_avg_score", "request_fields_match", "response_mentions"} <= names
    for custom in config.custom_metrics.values():
        assert callable(_get_metric_function(custom.code_config.name))


def invocation(text: str, estimate_args: dict | None) -> Invocation:
    tool_uses = [{"name": "list_options", "args": {}}]
    if estimate_args is not None:
        tool_uses.append({"name": "estimate", "args": estimate_args})
    return Invocation.model_validate(
        {
            "user_content": {"role": "user", "parts": [{"text": "q"}]},
            "final_response": {"role": "model", "parts": [{"text": text}]},
            "intermediate_data": {"tool_uses": tool_uses},
        }
    )


GOOD = "Low $1, likely $2, high $3. These are list prices as of the snapshot date."


def test_request_fields_metric(eval_set) -> None:
    case = eval_set.eval_cases[0]
    expected = case.conversation
    wanted = estimate_request(case)
    richer = {**wanted, "region": "us-central1"}
    richer["workload"] = {
        **wanted["workload"],
        "conversations_per_day": {"low": 1500, "likely": 2000, "high": 2500},
    }
    ok = metrics.request_fields_match(None, [invocation(GOOD, {"request": richer})], expected)
    assert ok.overall_score == 1.0 and ok.overall_eval_status == EvalStatus.PASSED

    wrong = {**wanted, "workload": {**wanted["workload"], "template": "research_analyst"}}
    bad = metrics.request_fields_match(None, [invocation(GOOD, {"request": wrong})], expected)
    assert bad.overall_score == 0.0 and bad.overall_eval_status == EvalStatus.FAILED

    missing = metrics.request_fields_match(None, [invocation(GOOD, None)], expected)
    assert missing.overall_score == 0.0


def test_response_mentions_metric() -> None:
    ok = metrics.response_mentions(None, [invocation(GOOD, None)], None)
    assert ok.overall_score == 1.0
    no_list = metrics.response_mentions(None, [invocation("Low 1, likely 2, high 3.", None)], None)
    assert no_list.overall_score == 0.0
