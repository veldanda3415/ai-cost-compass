import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import jsonschema

from ai_cost_compass.result import (
    CostLine,
    EstimateResult,
    Range,
    RunValues,
    Summary,
    Warning,
    WarningCode,
)

ROOT = Path(__file__).parents[2]


def load(name: str) -> dict:
    return json.loads((ROOT / "schema" / name).read_text())


def test_example_validates_against_request_schema() -> None:
    example = json.loads((ROOT / "examples" / "support_chatbot.json").read_text())
    jsonschema.validate(example, load("estimate-request.schema.json"))


def test_request_schema_rejects_bad_quantity() -> None:
    example = json.loads((ROOT / "examples" / "support_chatbot.json").read_text())
    example["workload"]["conversations_per_day"] = {"low": 1}
    validator = jsonschema.Draft202012Validator(load("estimate-request.schema.json"))
    assert list(validator.iter_errors(example))


def test_schemas_are_current() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "export_schema", ROOT / "scripts/export_schema.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name, (model, mode) in module.SCHEMAS.items():
        assert (ROOT / "schema" / name).read_text() == module.build(model, mode), name


def test_result_round_trip_and_money_as_strings() -> None:
    result = EstimateResult(
        summary=Summary(
            monthly=Range.cents(Decimal("1.005"), Decimal("2.015"), Decimal(3)),
            per_conversation=Range.zero(),
            per_1000_conversations=Range.zero(),
            one_time_setup=Range.zero(),
            snapshot_date=date(2026, 1, 1),
            as_of=date(2026, 12, 17),
            unpriced_lines=0,
        ),
        blocks=[],
        lines=[
            CostLine(
                block="ai_models",
                item="gemini.input.uncached",
                label="input",
                quantity=RunValues(low=3, likely=2, high=1),
                unit="tokens",
                rate_id="x",
                rate=Decimal("0.5"),
                rate_unit="per 1,000,000 tokens",
                free_tier_used=RunValues(low=0, likely=0, high=0),
                cost=Range.zero(),
                recurrence="monthly",
                quantity_source="preset",
                origin="curated",
                source_url=None,
                verified_on=None,
                priced=True,
            )
        ],
        warnings=[Warning(code=WarningCode.unpriced_rates, message="m")],
    )
    data = json.loads(result.model_dump_json())
    # half-even rounding to cents
    assert data["summary"]["monthly"] == {"low": "1.00", "likely": "2.02", "high": "3.00"}
    assert data["lines"][0]["rate"] == "0.5"
    jsonschema.validate(data, load("estimate-result.schema.json"))
    assert EstimateResult.model_validate(data) == result
