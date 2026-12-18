"""AI models block (docs/COST_MODEL.md section 3.1).

Prices any model the snapshot has per-token rates for: Gemini, partner models such as Claude,
and open models served per token. Each turn's input tokens split into uncached, cached (read
from the context cache) and written to the cache; output includes thinking tokens.

A model without a cached-input, cache-write or flex/batch price is never priced at another
model's rate: those tokens or turns are priced at the same model's normal rate and a
``rate_fallback`` warning says so. Any other missing rate (a priority tier, a regional
endpoint) is an error.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.model_tiers import resolve_model_name
from ai_cost_compass.options import load_options
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.providers.gcp.blocks._common import LineBuilder, q
from ai_cost_compass.resolve import PendingWarning, ResolvedRequest, turns_per_month

BLOCK = "ai_models"
ROLES = ("router", "main", "reasoning")
ONE = Decimal(1)
ZERO = Decimal(0)
BATCH = "flex_batch"
NORMAL = "standard"


def resolve_model(name: str, snapshot: RateStore, provider: str = "gcp") -> str:
    """Map an alias, a ``<family>:<tier>`` or a model id to a model id priced in the snapshot."""
    return resolve_model_name(name, snapshot, provider)


def role_models(resolved: ResolvedRequest) -> dict[str, str]:
    """Role -> model name (alias, tier or id). The main role defaults to the model dropdown."""
    out = {}
    for role in ROLES:
        line = resolved.line(f"model.role.{role}.share")
        model = line.attributes.get("model") if line else None
        out[role] = model or resolved.presets[BLOCK]["model"]
    return out


def endpoint_of(resolved: ResolvedRequest) -> str:
    return "global" if resolved.choices["model.endpoint"] == "global" else resolved.region


@dataclass(frozen=True)
class Plan:
    """Which rate each kind of token uses for one model, tier and band."""

    tier: str  # the tier the rates are read at (the requested one, or standard for batch)
    cached: str  # billable for cached input tokens
    written: str  # billable for tokens written to the cache
    batch_fallback: bool
    cached_fallback: bool
    write_fallback: bool


def plan(
    b: LineBuilder, snapshot: RateStore, model: str, tier: str, endpoint: str, band: str
) -> Plan:
    as_of = b.resolved.as_of

    def has(billable: str, rate_tier: str) -> bool:
        rid = b.rate(billable, model=model, tier=rate_tier, endpoint=endpoint, context_band=band)
        return snapshot.has_rate(rid, as_of)

    rate_tier, batch_fallback = tier, False
    if tier == BATCH and not has("model.input", BATCH):
        rate_tier, batch_fallback = NORMAL, True
    cached_ok = has("model.cached_input", rate_tier)
    write_ok = has("model.cache_write", rate_tier)
    return Plan(
        tier=rate_tier,
        cached="model.cached_input" if cached_ok else "model.input",
        written="model.cache_write" if write_ok else "model.input",
        batch_fallback=batch_fallback,
        cached_fallback=not cached_ok,
        write_fallback=not write_ok,
    )


def bands_of(snapshot: RateStore, model: str) -> tuple[str, str] | None:
    return snapshot.model_bands(model)


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> list[BillableLine]:
    b = LineBuilder(resolved, BLOCK)
    turns = turns_per_month(values)
    tier = resolved.presets[BLOCK]["tier"]
    endpoint = endpoint_of(resolved)

    input_tokens = q(values, "model.input_tokens_per_turn")
    output_tokens = q(values, "model.output_tokens_per_turn") + q(
        values, "model.thinking_tokens_per_turn"
    )
    cache = min(q(values, "model.cache_hit_share"), ONE)
    write = min(q(values, "model.cache_write_share"), ONE - cache)
    long_share = q(values, "model.long_context_share")
    per_second = load_options(resolved.provider).constant("audio_tokens_per_second")
    audio_in = q(values, "model.audio_input_seconds_per_turn") * per_second
    audio_out = q(values, "model.audio_output_seconds_per_turn") * per_second
    batch = q(values, "model.batch_share")
    models = role_models(resolved)

    for role in ROLES:
        share = q(values, f"model.role.{role}.share")
        if share <= 0:
            continue
        model = resolve_model(models[role], snapshot, resolved.provider)
        prefix = "model" if role == "main" else f"model.{role}"
        role_turns = turns * share
        bands = bands_of(snapshot, model)
        if bands is None:
            band_split = (("none", ONE),)
        else:
            band_split = ((bands[0], ONE - long_share), (bands[1], long_share))
        for seg_tier, seg_turns in (
            (BATCH, role_turns * batch),
            (tier, role_turns * (ONE - batch)),
        ):
            for band, band_share in band_split:
                band_turns = seg_turns * band_share
                p = plan(b, snapshot, model, seg_tier, endpoint, band)
                params = {
                    "model": model,
                    "tier": p.tier,
                    "endpoint": endpoint,
                    "context_band": band,
                }
                suffix = f" ({role}, {p.tier}, {band})"
                b.add(
                    f"{prefix}.input.uncached",
                    f"{model} input tokens (uncached){suffix}",
                    "model.input",
                    band_turns * input_tokens * (ONE - cache - write),
                    "tokens",
                    source_item="model.input_tokens_per_turn",
                    **params,
                )
                cached_note = "" if not p.cached_fallback else ", at the input rate"
                b.add(
                    f"{prefix}.input.cached",
                    f"{model} cached input tokens{cached_note}{suffix}",
                    p.cached,
                    band_turns * input_tokens * cache,
                    "tokens",
                    source_item="model.cache_hit_share",
                    **params,
                )
                write_note = "" if not p.write_fallback else ", at the input rate"
                b.add(
                    f"{prefix}.input.cache_write",
                    f"{model} tokens written to the cache{write_note}{suffix}",
                    p.written,
                    band_turns * input_tokens * write,
                    "tokens",
                    source_item="model.cache_write_share",
                    **params,
                )
                b.add(
                    f"{prefix}.output",
                    f"{model} output tokens, thinking included{suffix}",
                    "model.output",
                    band_turns * output_tokens,
                    "tokens",
                    source_item="model.output_tokens_per_turn",
                    **params,
                )
                b.add(
                    f"{prefix}.input.audio",
                    f"{model} audio input tokens{suffix}",
                    "model.input_audio",
                    band_turns * audio_in,
                    "tokens",
                    source_item="model.audio_input_seconds_per_turn",
                    **params,
                )
                b.add(
                    f"{prefix}.output.audio",
                    f"{model} audio output tokens{suffix}",
                    "model.output_audio",
                    band_turns * audio_out,
                    "tokens",
                    source_item="model.audio_output_seconds_per_turn",
                    **params,
                )

    storage = q(values, "model.cache_storage_token_hours")
    if storage > 0:
        model = resolve_model(models["main"], snapshot, resolved.provider)
        b.add(
            "model.cache_storage",
            f"{model} context cache storage",
            "model.cache_storage",
            storage,
            "token_hours",
            model=model,
            endpoint=endpoint,
        )
    return b.lines()


def _max(resolved: ResolvedRequest, item: str) -> Decimal:
    line = resolved.line(item)
    return ZERO if line is None else max(line.low, line.likely, line.high)


def pending_warnings(resolved: ResolvedRequest, snapshot: RateStore) -> list[PendingWarning]:
    out: list[PendingWarning] = []
    line = resolved.line("model.long_context_share")
    if line is not None and line.high > 0:
        out.append(
            PendingWarning(
                code="long_context",
                message=(
                    f"Up to {line.high:%} of turns exceed the model's long-context threshold and "
                    "are priced at long-context rates where the model has them."
                ),
                items=[line.item],
            )
        )

    b = LineBuilder(resolved, BLOCK)
    tier = resolved.presets[BLOCK]["tier"]
    endpoint = endpoint_of(resolved)
    tiers = {tier} | ({BATCH} if _max(resolved, "model.batch_share") > 0 else set())
    caching = _max(resolved, "model.cache_hit_share") > 0
    writing = _max(resolved, "model.cache_write_share") > 0
    models = role_models(resolved)
    seen: set[str] = set()
    for role in ROLES:
        if _max(resolved, f"model.role.{role}.share") <= 0:
            continue
        model = resolve_model(models[role], snapshot, resolved.provider)
        bands = bands_of(snapshot, model)
        band = "none" if bands is None else bands[0]
        for seg_tier in sorted(tiers):
            p = plan(b, snapshot, model, seg_tier, endpoint, band)
            problems = []
            if p.batch_fallback:
                problems.append(
                    (
                        "model.batch_share",
                        "has no flex / batch price; batch turns are priced at the standard tier",
                    )
                )
            if caching and p.cached_fallback:
                problems.append(
                    (
                        "model.cache_hit_share",
                        f"has no cached-input price at the {p.tier} tier; "
                        "cached input tokens are priced as normal input",
                    )
                )
            if writing and p.write_fallback:
                problems.append(
                    (
                        "model.cache_write_share",
                        f"has no cache-write price at the {p.tier} tier; "
                        "tokens written to the cache are priced as normal input",
                    )
                )
            for item, text in problems:
                message = f"{model} {text}."
                if message in seen:
                    continue
                seen.add(message)
                out.append(PendingWarning(code="rate_fallback", message=message, items=[item]))
    return out
