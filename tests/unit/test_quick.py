"""quick_estimate: a use case in words, priced at every size, answered the same everywhere."""

import pytest
from pydantic import ValidationError

from ai_cost_compass.engine.quick import keyword_matches, pick_template, quick_estimate
from ai_cost_compass.options import load_options, load_template, template_names
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import SIZE_NAMES, QuickEstimateRequest

CAR_RENTAL = "estimate the cost for car rental company for automating complete work flow"


@pytest.fixture(scope="module")
def store():
    return load_snapshot()


@pytest.fixture(scope="module")
def car_rental(store):
    return quick_estimate(QuickEstimateRequest(use_case=CAR_RENTAL), store=store)


def test_keyword_matches_returns_the_users_words() -> None:
    assert keyword_matches("Automating our Work-Flow!", ["automat*", "work flow*", "sql"]) == [
        "automating",
        "work flow",
    ]
    assert keyword_matches("biology", ["bi"]) == []  # whole words unless the keyword has *


@pytest.mark.parametrize(
    ("use_case", "template"),
    [
        (CAR_RENTAL, "workflow_operator"),
        ("a voice agent answering phone calls for a dentist", "voice_agent"),
        ("invoice processing: extract totals from scanned invoices", "batch_extraction"),
        ("let managers ask questions of our sales data in SQL", "text_to_sql"),
        ("customer support chatbot for an online shop", "support_chatbot"),
        ("a team of agents with a router and a reasoning model", "multi_agent_orchestrator"),
        ("write marketing blog articles in bulk", "content_generation"),
        ("help our developers review pull requests", "coding_assistant"),
    ],
)
def test_pick_template(use_case: str, template: str) -> None:
    picked, matched, source = pick_template(use_case, load_options("gcp"), "gcp")
    assert picked == template
    assert matched and source == "keywords"


def test_no_match_gives_the_default_template() -> None:
    options = load_options("gcp")
    assert pick_template("zzz qqq", options, "gcp") == (
        options.quick.default_template,
        [],
        "default",
    )


def test_every_template_has_keywords() -> None:
    for name in template_names("gcp"):
        assert load_template("gcp", name).keywords, name


def test_quick_prices_every_size(car_rental) -> None:
    assert car_rental.template == "workflow_operator"
    assert car_rental.template_source == "keywords"
    assert "automating" in car_rental.matched_keywords
    assert [s.size for s in car_rental.sizes] == list(SIZE_NAMES)
    likely = [s.monthly.likely for s in car_rental.sizes]
    assert likely == sorted(likely) and len(set(likely)) == 3
    assert all(s.unpriced_lines == 0 for s in car_rental.sizes)
    mid = next(s for s in car_rental.sizes if s.size == "mid")
    assert "10 TB scanned" in mid.data_summary
    assert mid.request["workload"]["template"] == "workflow_operator"
    assert mid.request["workload"]["size"] == "mid"


def test_cheaper_versions_really_save(car_rental) -> None:
    mid = next(s for s in car_rental.sizes if s.size == car_rental.reference_size)
    assert car_rental.cheaper_versions
    for version in car_rental.cheaper_versions:
        assert version.saving.likely > 0
        assert version.monthly.likely < mid.monthly.likely
    likely = [v.monthly.likely for v in car_rental.cheaper_versions]
    assert likely == sorted(likely)
    # Already short answers and heavy caching in this template: those versions save nothing.
    names = [v.name for v in car_rental.cheaper_versions]
    assert "Short answers" not in names and "Heavy context caching" not in names


def test_answer_is_written_from_the_result(car_rental) -> None:
    text = car_rental.answer_markdown
    for size in car_rental.sizes:
        assert size.label in text
        assert f"**${size.monthly.likely:,.2f}**" in text
    assert "Google Cloud only" in text
    assert car_rental.snapshot_date.isoformat() in text
    assert "$-" not in text and "-$" not in text
    assert "### Not included" in text


def test_answer_is_deterministic(store, car_rental) -> None:
    again = quick_estimate(QuickEstimateRequest(use_case=CAR_RENTAL), store=store)
    assert again.answer_markdown == car_rental.answer_markdown


def test_named_template_wins(store) -> None:
    result = quick_estimate(
        QuickEstimateRequest(use_case=CAR_RENTAL, template="multi_agent_orchestrator"),
        store=store,
    )
    assert result.template == "multi_agent_orchestrator"
    assert result.template_source == "user"


def test_template_without_bigquery_says_so(store) -> None:
    result = quick_estimate(
        QuickEstimateRequest(use_case="coding help for developers"), store=store
    )
    assert result.template == "coding_assistant"
    assert all(s.data_summary == "No data warehouse in this template." for s in result.sizes)


def test_custom_template_is_rejected() -> None:
    with pytest.raises(ValidationError):
        QuickEstimateRequest(use_case="x", template="custom")


def test_compare_summary_says_saves() -> None:
    from ai_cost_compass.engine.compare import compare
    from ai_cost_compass.request import EstimateRequest, Variant
    from ai_cost_compass.server import compare_summary

    base = EstimateRequest.model_validate({"workload": {"template": "workflow_operator"}})
    result = compare(
        base,
        [
            Variant(
                name="lite",
                overrides={"blocks": {"ai_models": {"preset": {"model": "google:low"}}}},
            )
        ],
    )
    text = compare_summary(result)
    assert "lite $" in text and "(saves $" in text
    assert "$-" not in text and "-$" not in text
