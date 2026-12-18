"""``list_options()``: the workload row, blocks, dropdowns, templates and snapshot models.

Shared by the CLI, the MCP ``list_options`` tool, the HTTP ``/options`` route and the agent.
"""

from __future__ import annotations

from typing import Any

from ai_cost_compass.model_tiers import list_price, model_tiers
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
    tiers = model_tiers(store, provider)
    families = [
        {
            "family": family,
            "label": info.label,
            "tiers": {pick.tier: pick.model for pick in tiers.get(family, [])},
        }
        for family, info in options.model_families.items()
    ]
    details = {}
    for model_id in models:
        info = options.models.get(model_id)
        price = list_price(store, model_id)
        details[model_id] = {
            "label": info.label if info else model_id,
            "family": info.family if info else None,
            "line": info.line if info else None,
            "version": info.version if info else None,
            "list_price_1m_in_plus_1m_out": None if price is None else format(price, "f"),
        }
    return {
        "provider": provider,
        "snapshot_date": store.snapshot_date.isoformat(),
        "default_region": options.default_region,
        "workload": options.workload.model_dump(mode="json", exclude_none=True),
        "blocks": blocks,
        "templates": templates,
        "models": models,
        "model_details": details,
        "model_families": families,
        "model_tier_rule": (
            "Within each family only the newest version of each product line counts; those are "
            "ranked by the list price of 1M input plus 1M output tokens (standard tier, global "
            "endpoint, short context): the most expensive is high, the cheapest low, the middle "
            "one medium. Name one as <family>:<tier>, for example anthropic:medium. Tiers rank "
            "cost only, not quality."
        ),
        "disclaimer": DISCLAIMER,
    }
