"""The user guide names the real tools, templates, routes and commands, and its example
requests are valid."""

import json
import re
from pathlib import Path

from ai_cost_compass.options import template_names
from ai_cost_compass.request import EstimateRequest
from ai_cost_compass.resolve import resolve
from ai_cost_compass.server import TOOL_ORDER

ROOT = Path(__file__).parents[2]
GUIDE = (ROOT / "docs" / "USER_GUIDE.md").read_text()


def test_guide_names_every_tool_template_and_route() -> None:
    for tool in TOOL_ORDER:
        assert f"| `{tool}` |" in GUIDE, tool
    for name in template_names("gcp"):
        assert f"| `{name}` |" in GUIDE, name
    for route in ["/estimate", "/compare", "/compare-models", "/options", "/catalog", "/healthz"]:
        assert f" {route}" in GUIDE, route
    for command in ["options", "estimate", "compare", "compare-models", "search", "sources"]:
        assert f"`ai-cost-compass {command}" in GUIDE, command


def test_guide_example_request_resolves() -> None:
    blocks = re.findall(r"```json\n(.*?)```", GUIDE, flags=re.S)
    requests = [json.loads(b) for b in blocks if b.lstrip().startswith('{\n  "workload"')]
    assert requests
    for body in requests:
        resolve(EstimateRequest.model_validate(body))
