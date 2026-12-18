"""``list_options()``: the workload row, blocks, dropdowns, templates and snapshot models.

Shared by the CLI, the MCP ``list_options`` tool, the HTTP ``/options`` route and the agent.
"""

from __future__ import annotations

from typing import Any

from ai_cost_compass.options import load_options, load_template, template_names
from ai_cost_compass.pricing.store import RateStore, load_snapshot
from ai_cost_compass.result import DISCLAIMER


def list_options(provider: str = "gcp", store: RateStore | None = None) -> dict[str, Any]:
    store = store or load_snapshot()
    options = load_options(provider)
    models = store.models()
    blocks: dict[str, Any] = {}
    for block_id, block in options.blocks.items():
        dropdowns: dict[str, Any] = {}
        for dropdown_id, dropdown in block.dropdowns.items():
            if dropdown.values_from == "snapshot":
                values = [
                    {"id": alias, "label": alias, "model_id": model_id, "sets": {}}
                    for alias, model_id in dropdown.aliases.items()
                ] + [{"id": m, "label": m, "model_id": m, "sets": {}} for m in models]
            else:
                values = [
                    {
                        "id": value_id,
                        "label": value.label,
                        "description": value.description,
                        "sets": value.model_dump(mode="json")["sets"],
                    }
                    for value_id, value in dropdown.values.items()
                ]
            dropdowns[dropdown_id] = {
                "label": dropdown.label,
                "default": dropdown.default,
                "values": values,
            }
        blocks[block_id] = {
            "label": block.label,
            "dropdowns": dropdowns,
            "advanced": [
                spec.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
                | {"id": spec.id, "kind": spec.kind}
                for spec in block.advanced
            ],
        }
    templates = []
    for name in template_names(provider):
        template = load_template(provider, name)
        templates.append(template.model_dump(mode="json", exclude_defaults=True))
    return {
        "provider": provider,
        "snapshot_date": store.snapshot_date.isoformat(),
        "default_region": options.default_region,
        "workload": options.workload.model_dump(mode="json", exclude_none=True),
        "blocks": blocks,
        "templates": templates,
        "models": models,
        "disclaimer": DISCLAIMER,
    }
