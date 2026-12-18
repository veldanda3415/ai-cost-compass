import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_cost_compass.request import EstimateRequest, QuantityRange

EXAMPLE = Path(__file__).parents[2] / "examples" / "support_chatbot.json"


def test_example_validates() -> None:
    request = EstimateRequest.model_validate_json(EXAMPLE.read_text())
    assert request.workload.template == "support_chatbot"
    assert request.workload.conversations_per_day == QuantityRange.of(2000)
    assert request.blocks.ai_models is not None
    assert request.blocks.ai_models.preset["model"] == "gemini-flash"
    assert request.extras[0].catalog_service == "Pub/Sub"


def test_plain_number_becomes_equal_range() -> None:
    q = QuantityRange.of(1500)
    assert q.low == q.likely == q.high == Decimal(1500)
    assert isinstance(q.low, Decimal)


def test_float_has_no_binary_noise() -> None:
    assert QuantityRange.of(0.1).likely == Decimal("0.1")


def test_low_above_high_fails() -> None:
    with pytest.raises(ValidationError, match="low <= likely <= high"):
        QuantityRange.of({"low": 10, "likely": 5, "high": 1})


def test_negative_fails() -> None:
    with pytest.raises(ValidationError, match="non-negative"):
        QuantityRange.of(-1)


def test_unknown_top_level_field_fails() -> None:
    with pytest.raises(ValidationError):
        EstimateRequest.model_validate({"workload": {}, "surprise": 1})


def test_only_workload_required() -> None:
    request = EstimateRequest.model_validate({"workload": {}})
    assert request.provider == "gcp"
    assert request.currency == "USD"
    assert request.schema_version == "1.0"
    assert request.extras == []
    assert request.workload.template == "support_chatbot"
    with pytest.raises(ValidationError):
        EstimateRequest.model_validate({})


def test_currency_must_be_usd() -> None:
    with pytest.raises(ValidationError, match="only USD"):
        EstimateRequest.model_validate({"workload": {}, "currency": "EUR"})


def test_unknown_schema_major_fails() -> None:
    EstimateRequest.model_validate({"workload": {}, "schema_version": "1.7"})
    with pytest.raises(ValidationError, match="unsupported schema_version"):
        EstimateRequest.model_validate({"workload": {}, "schema_version": "2.0"})


def test_quantities_serialise_as_numbers() -> None:
    request = EstimateRequest.model_validate(
        {"workload": {"conversations_per_day": {"low": 1, "likely": 2.5, "high": 4}}}
    )
    dumped = json.loads(request.model_dump_json())
    assert dumped["workload"]["conversations_per_day"] == {"low": 1, "likely": 2.5, "high": 4}
    assert EstimateRequest.model_validate(dumped) == request
