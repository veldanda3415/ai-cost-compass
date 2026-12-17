"""Custom ADK eval metrics for cost_architect (used by agent/eval/test_config.json).

``request_fields_match``: every ``estimate`` call in the expected trajectory names only the
key request fields a case cares about (template, conversations_per_day, retrieval,
bigquery_pricing, ...). The invocation scores 1.0 when some actual ``estimate`` call carries
all of those fields with the same values, else 0.0. Fields the case does not name are free.

``response_mentions``: the final response mentions low, likely, high and list prices.

Both are plain functions with the ADK custom metric signature
``(eval_metric, actual_invocations, expected_invocations, conversation_scenario)``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from google.adk.evaluation.eval_case import Invocation, get_all_tool_calls
from google.adk.evaluation.evaluator import EvalStatus, EvaluationResult, PerInvocationResult

ESTIMATE = "estimate"
PASS_SCORE = 1.0
REQUIRED_MENTIONS = (r"\blow\b", r"\blikely\b", r"\bhigh\b", r"\blist prices?\b")


def leaves(value: Any, path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Any]]:
    """Every (path, leaf value) in a nested dict."""
    if isinstance(value, dict) and value:
        for key, inner in value.items():
            yield from leaves(inner, (*path, str(key)))
    else:
        yield path, value


def lookup(value: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return _MISSING
        value = value[key]
    return value


_MISSING = object()


def same(expected: Any, actual: Any) -> bool:
    """Equal, treating a plain number and a {low, likely, high} range's likely as the same."""
    if isinstance(actual, dict) and "likely" in actual and not isinstance(expected, dict):
        actual = actual["likely"]
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return float(expected) == float(actual)
    return expected == actual


def contains(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    return all(same(leaf, lookup(actual, path)) for path, leaf in leaves(expected))


def _estimate_args(invocation: Invocation) -> list[dict[str, Any]]:
    return [
        dict(call.args or {})
        for call in get_all_tool_calls(invocation.intermediate_data)
        if call.name == ESTIMATE
    ]


def _status(score: float) -> EvalStatus:
    return EvalStatus.PASSED if score >= PASS_SCORE else EvalStatus.FAILED


def _result(per: list[PerInvocationResult]) -> EvaluationResult:
    if not per:
        return EvaluationResult()
    overall = sum(p.score or 0.0 for p in per) / len(per)
    return EvaluationResult(
        overall_score=overall, overall_eval_status=_status(overall), per_invocation_results=per
    )


def request_fields_match(
    eval_metric: Any,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None,
    conversation_scenario: Any = None,
) -> EvaluationResult:
    per: list[PerInvocationResult] = []
    for actual, expected in zip(actual_invocations, expected_invocations or [], strict=False):
        wanted = _estimate_args(expected)
        if not wanted:
            continue
        got = _estimate_args(actual)
        score = 1.0 if all(any(contains(w, g) for g in got) for w in wanted) else 0.0
        per.append(
            PerInvocationResult(
                actual_invocation=actual,
                expected_invocation=expected,
                score=score,
                eval_status=_status(score),
            )
        )
    return _result(per)


def _text(invocation: Invocation) -> str:
    content = invocation.final_response
    if content is None or not content.parts:
        return ""
    return " ".join(part.text or "" for part in content.parts)


def response_mentions(
    eval_metric: Any,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None,
    conversation_scenario: Any = None,
) -> EvaluationResult:
    per: list[PerInvocationResult] = []
    expected_list = list(expected_invocations or [])
    for index, actual in enumerate(actual_invocations):
        text = _text(actual).lower()
        score = 1.0 if all(re.search(p, text) for p in REQUIRED_MENTIONS) else 0.0
        per.append(
            PerInvocationResult(
                actual_invocation=actual,
                expected_invocation=expected_list[index] if index < len(expected_list) else None,
                score=score,
                eval_status=_status(score),
            )
        )
    # Only the last turn has to give the figures; earlier turns may be clarifying questions.
    return _result(per[-1:])
