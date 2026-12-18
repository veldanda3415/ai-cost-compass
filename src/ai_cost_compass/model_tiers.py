"""Model names and tiers: aliases, ``<family>:<tier>`` and the tier rule.

The provider's options file lists each model with its family, product line and version. The
tiers are worked out from that list and the snapshot's prices, never typed in:

1. In each family, only the newest version of each line counts.
2. Those models are ranked by list price: 1M input plus 1M output tokens at the standard tier,
   global endpoint (regional for a model offered only regionally) and short context
   (``list_price``). Ties go to the newer version, then the id.
3. The most expensive is ``high`` and the cheapest ``low``. ``medium`` is the middle one, or
   the cheaper of the two middle ones when the count is even. A family with two models has
   ``high`` and ``low``; a family with one model has only ``medium``.

The rule ranks cost only. It says nothing about quality.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

from ai_cost_compass.options import Options, load_options
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.resolve import UnknownOption

TIERS: tuple[str, ...] = ("high", "medium", "low")
MODEL_DROPDOWN = ("ai_models", "model")
PER_MILLION = Decimal(1_000_000)


class UnknownModel(UnknownOption):
    pass


@dataclass(frozen=True)
class TierPick:
    family: str
    tier: str
    model: str
    #: list price of 1M input plus 1M output tokens (standard tier, global, short context)
    list_price: Decimal


def list_price(store: RateStore, model: str) -> Decimal | None:
    """Price of 1M input plus 1M output tokens at the standard tier and short context, at the
    global endpoint (or the regional one for a model offered only regionally). None when
    either is not priced."""
    total = Decimal(0)
    for dimension in ("input", "output"):
        rows = [
            r
            for r in store.snapshot.rates
            if r.family == "model_tokens"
            and r.model == model
            and r.dimension == dimension
            and r.tier == "standard"
            and (r.context_band == "none" or r.context_band.startswith("le_"))
            and r.in_effect(store.snapshot_date)
            and r.price_usd is not None
        ]
        if not rows:
            return None
        row = min(rows, key=lambda r: (r.endpoint != "global", r.region or ""))
        assert row.price_usd is not None
        total += row.price_usd * PER_MILLION / row.unit_size
    return total


def _rank(options: Options, store: RateStore) -> dict[str, list[TierPick]]:
    priced = set(store.models())
    current: dict[str, dict[str, list[str]]] = {}  # family -> line -> newest model ids
    for model_id, info in options.models.items():
        if model_id not in priced:
            continue
        lines = current.setdefault(info.family, {})
        newest = lines.get(info.line, [])
        if not newest:
            lines[info.line] = [model_id]
            continue
        best = options.models[newest[0]].version_key()
        if info.version_key() > best:
            lines[info.line] = [model_id]
        elif info.version_key() == best:
            newest.append(model_id)

    out: dict[str, list[TierPick]] = {}
    for family in options.model_families:
        candidates = []
        for ids in current.get(family, {}).values():
            for model_id in ids:
                price = list_price(store, model_id)
                if price is not None:
                    version = options.models[model_id].version_key()
                    candidates.append((price, version, model_id))
        if not candidates:
            continue
        # Most expensive first; ties go to the newer version, then the id.
        candidates.sort(key=lambda c: (-c[0], tuple(-v for v in c[1]), c[2]))
        n = len(candidates)
        if n == 1:
            picks = {"medium": candidates[0]}
        elif n == 2:
            picks = {"high": candidates[0], "low": candidates[1]}
        else:
            picks = {"high": candidates[0], "medium": candidates[n // 2], "low": candidates[-1]}
        out[family] = [
            TierPick(family=family, tier=tier, model=picks[tier][2], list_price=picks[tier][0])
            for tier in TIERS
            if tier in picks
        ]
    return out


@lru_cache(maxsize=16)
def _tiers(provider: str, store: RateStore) -> dict[str, list[TierPick]]:
    return _rank(load_options(provider), store)


def model_tiers(store: RateStore, provider: str = "gcp") -> dict[str, list[TierPick]]:
    """Family -> its tier picks (high, medium, low as the family offers them)."""
    return _tiers(provider, store)


def tier_picks(store: RateStore, provider: str = "gcp") -> list[TierPick]:
    """Every family's picks, families in options order, tiers high to low."""
    return [pick for picks in model_tiers(store, provider).values() for pick in picks]


def aliases(provider: str = "gcp") -> dict[str, str]:
    block, dropdown = MODEL_DROPDOWN
    return load_options(provider).block(block).dropdowns[dropdown].aliases


def resolve_model_name(name: str, store: RateStore, provider: str = "gcp") -> str:
    """Map an alias (``claude-sonnet``), a tier (``anthropic:medium``) or a model id to a model
    id priced in the snapshot."""
    alias_map = aliases(provider)
    model_id = alias_map.get(name, name)
    if ":" in model_id:
        family, _, tier = model_id.partition(":")
        tiers = model_tiers(store, provider)
        if family not in tiers:
            raise UnknownModel(
                f"unknown model family {family!r} in {name!r}; families: {', '.join(tiers)}"
            )
        by_tier = {pick.tier: pick.model for pick in tiers[family]}
        if tier not in by_tier:
            raise UnknownModel(
                f"family {family!r} has no {tier!r} tier; it offers {', '.join(by_tier)}"
            )
        return by_tier[tier]
    models = store.models()
    if model_id not in models:
        raise UnknownModel(
            f"unknown model {name!r}; use a <family>:<tier> such as anthropic:medium, an alias "
            f"({', '.join(alias_map)}) or a model id ({', '.join(models)})"
        )
    return model_id
