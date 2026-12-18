"""AI models block (docs/COST_MODEL.md section 3.1)."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.options import load_options
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.providers.gcp.blocks._common import LineBuilder, q
from ai_cost_compass.resolve import (
    PendingWarning,
    ResolvedRequest,
    UnknownOption,
    turns_per_month,
)

BLOCK = "ai_models"
ROLES = ("router", "main", "reasoning")
ONE = Decimal(1)


def resolve_model(name: str, snapshot: RateStore, provider: str = "gcp") -> str:
    """Map an alias (``gemini-flash``) or a model id to a model id priced in the snapshot."""
    aliases = load_options(provider).block(BLOCK).dropdowns["model"].aliases
    models = snapshot.models()
    model_id = aliases.get(name, name)
    if model_id not in models:
        raise UnknownOption(
            f"unknown model {name!r}; allowed values: {', '.join(list(aliases) + models)}"
        )
    return model_id


def role_models(resolved: ResolvedRequest) -> dict[str, str]:
    """Role -> model name (alias or id). The main role defaults to the model dropdown."""
    out = {}
    for role in ROLES:
        line = resolved.line(f"gemini.role.{role}.share")
        model = line.attributes.get("model") if line else None
        out[role] = model or resolved.presets[BLOCK]["model"]
    return out


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> list[BillableLine]:
    b = LineBuilder(resolved, BLOCK)
    turns = turns_per_month(values)
    tier = resolved.presets[BLOCK]["tier"]
    endpoint = "global" if resolved.choices["gemini.endpoint"] == "global" else resolved.region

    input_tokens = q(values, "gemini.input_tokens_per_turn")
    output_tokens = q(values, "gemini.output_tokens_per_turn") + q(
        values, "gemini.thinking_tokens_per_turn"
    )
    cache = q(values, "gemini.cache_hit_share")
    long_share = q(values, "gemini.long_context_share")
    batch = q(values, "gemini.batch_share")
    models = role_models(resolved)

    for role in ROLES:
        share = q(values, f"gemini.role.{role}.share")
        if share <= 0:
            continue
        model = resolve_model(models[role], snapshot, resolved.provider)
        prefix = "gemini" if role == "main" else f"gemini.{role}"
        role_turns = turns * share
        for seg_tier, seg_turns in (
            ("flex_batch", role_turns * batch),
            (tier, role_turns * (ONE - batch)),
        ):
            for band, band_turns in (
                ("le_200k", seg_turns * (ONE - long_share)),
                ("gt_200k", seg_turns * long_share),
            ):
                params = {
                    "model": model,
                    "tier": seg_tier,
                    "endpoint": endpoint,
                    "context_band": band,
                }
                suffix = f" ({role}, {seg_tier}, {band})"
                b.add(
                    f"{prefix}.input.uncached",
                    f"{model} input tokens (uncached){suffix}",
                    "gemini.input",
                    band_turns * input_tokens * (ONE - cache),
                    "tokens",
                    source_item="gemini.input_tokens_per_turn",
                    **params,
                )
                b.add(
                    f"{prefix}.input.cached",
                    f"{model} cached input tokens{suffix}",
                    "gemini.cached_input",
                    band_turns * input_tokens * cache,
                    "tokens",
                    source_item="gemini.cache_hit_share",
                    **params,
                )
                b.add(
                    f"{prefix}.output",
                    f"{model} output tokens, thinking included{suffix}",
                    "gemini.output",
                    band_turns * output_tokens,
                    "tokens",
                    source_item="gemini.output_tokens_per_turn",
                    **params,
                )

    storage = q(values, "gemini.cache_storage_token_hours")
    if storage > 0:
        model = resolve_model(models["main"], snapshot, resolved.provider)
        b.add(
            "gemini.cache_storage",
            f"{model} context cache storage",
            "gemini.cache_storage",
            storage,
            "token_hours",
            model=model,
            endpoint=endpoint,
        )
    return b.lines()


def pending_warnings(resolved: ResolvedRequest) -> list[PendingWarning]:
    line = resolved.line("gemini.long_context_share")
    if line is None or line.high <= 0:
        return []
    return [
        PendingWarning(
            code="long_context",
            message=(
                f"Up to {line.high:%} of turns exceed the long-context threshold and are priced "
                "at long-context rates."
            ),
            items=[line.item],
        )
    ]
