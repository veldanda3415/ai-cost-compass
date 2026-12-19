"""Write the JSON Schemas for the request and the result into ``schema/``.

Run with ``make schema``. CI regenerates them and fails if ``git diff schema/`` is not empty.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ai_cost_compass.request import (
    CompareModelsRequest,
    CompareRequest,
    EstimateRequest,
    QuickEstimateRequest,
)
from ai_cost_compass.result import (
    CompareModelsResult,
    CompareResult,
    EstimateResult,
    QuickEstimateResult,
)

ROOT = Path(__file__).resolve().parents[1]

SCHEMAS = {
    "estimate-request.schema.json": (EstimateRequest, "validation"),
    "estimate-result.schema.json": (EstimateResult, "serialization"),
    "compare-request.schema.json": (CompareRequest, "validation"),
    "compare-result.schema.json": (CompareResult, "serialization"),
    "compare-models-request.schema.json": (CompareModelsRequest, "validation"),
    "compare-models-result.schema.json": (CompareModelsResult, "serialization"),
    "quick-estimate-request.schema.json": (QuickEstimateRequest, "validation"),
    "quick-estimate-result.schema.json": (QuickEstimateResult, "serialization"),
}


def build(model: type, mode: str) -> str:
    schema = model.model_json_schema(mode=mode)  # type: ignore[attr-defined]
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **schema}
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main(out_dir: Path = ROOT / "schema") -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, (model, mode) in SCHEMAS.items():
        (out_dir / name).write_text(build(model, mode), encoding="utf-8")
        print(f"wrote {out_dir / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
