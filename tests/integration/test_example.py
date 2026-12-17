import json
from pathlib import Path

import jsonschema

from ai_cost_compass.engine.estimate import estimate
from ai_cost_compass.pricing.store import load_snapshot
from ai_cost_compass.request import EstimateRequest

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "test_snapshot.json"
EXAMPLE = EstimateRequest.model_validate_json(
    (ROOT / "examples" / "support_chatbot.json").read_text()
)


def test_example_ranges_are_ordered() -> None:
    result = estimate(EXAMPLE, store=load_snapshot(FIXTURE))
    monthly = result.summary.monthly
    assert monthly.low <= monthly.likely <= monthly.high
    assert monthly.likely > 0
    for block in result.blocks:
        assert block.low <= block.likely <= block.high, block.block
    assert result.summary.unpriced_lines == 0


def test_example_lines_are_traced() -> None:
    result = estimate(EXAMPLE, store=load_snapshot(FIXTURE))
    for line in result.lines:
        assert line.rate_id and line.source_url and line.verified_on, line.item
    blocks = {line.block for line in result.lines}
    assert blocks == {"ai_models", "knowledge", "data", "compute", "network_ops", "extras"}
    # the example's HA VPN choice produces VPN lines; no estimated overhead
    assert any("vpn_tunnel_hour" in line.rate_id for line in result.lines)
    assert all(line.quantity_source != "derived" for line in result.lines)
    codes = {w.code.value for w in result.warnings}
    assert "catalog_match_by_name" in codes  # sku_id "picked-from-search" is a placeholder


def test_example_result_validates_against_schema() -> None:
    schema = json.loads((ROOT / "schema" / "estimate-result.schema.json").read_text())
    for store in (load_snapshot(FIXTURE), load_snapshot()):
        result = estimate(EXAMPLE, store=store)
        jsonschema.validate(json.loads(result.model_dump_json()), schema)
