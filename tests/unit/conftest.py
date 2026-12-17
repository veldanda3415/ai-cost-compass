import pytest

from ai_cost_compass.request import EstimateRequest
from ai_cost_compass.resolve import resolve

SMALL = {"conversations_per_day": 100, "turns_per_conversation": 1, "days_per_month": 10}


def pin_all_quantities(blocks: dict, workload: dict | None = None) -> dict:
    """The blocks of a request with every resolved quantity pinned to its likely value."""
    body = {"as_of": "2026-12-17", "workload": workload or SMALL, "blocks": blocks}
    resolved = resolve(EstimateRequest.model_validate(body))
    out: dict[str, dict] = {}
    for line in resolved.lines:
        if line.block in ("workload", "extras") or line.item.startswith("compute.tool_services."):
            continue
        out.setdefault(line.block, {"preset": resolved.presets[line.block], "advanced": []})
        out[line.block]["advanced"].append({"item": line.item, "quantity": float(line.likely)})
    for block, given in blocks.items():
        for item in given.get("advanced", []):
            if item["item"].startswith("compute.tool_services.") or "attributes" in item:
                out[block]["advanced"].append(item)
    return out


@pytest.fixture
def pin_all():
    return pin_all_quantities
