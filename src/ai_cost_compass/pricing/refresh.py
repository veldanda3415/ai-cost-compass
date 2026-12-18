"""Write catalog-derived prices back into the curated rate files (build time only).

The rate files stay the one place a price lives: a refresh rewrites ``price_usd``, ``tiers``,
the free-tier quantity, ``sku_id`` and the verification stamp of every ``prefer: catalog`` row
whose SKU it found, so a price change shows up as a reviewable diff and an offline build keeps
the prices. This module never calls the network; ``scripts/refresh_rates.py`` passes it the
catalog rows the network client fetched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from ai_cost_compass.pricing.build import (
    NOT_CURATED,
    load_curated,
    match_catalog,
    price_from_catalog,
)
from ai_cost_compass.pricing.models import RateRecord

if TYPE_CHECKING:
    from ai_cost_compass.pricing.catalog import ModelSkus

HEADER_SPLIT = "\nrates:\n"
WRITTEN_FIELDS = (
    "price_usd",
    "tiers",
    "free_tier",
    "sku_id",
    "verified_on",
    "verified_by",
    "notes",
)


@dataclass(frozen=True)
class Change:
    rate_id: str
    old: str
    new: str
    sku_id: str | None


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def describe(row: RateRecord) -> str:
    """A one-line price summary used in the refresh report."""
    if row.tiers:
        parts = [f"{_text(t.start)}+: {_text(t.price_usd)}" for t in row.tiers]
        price = "tiers " + ", ".join(parts)
    else:
        price = str(_text(row.price_usd))
    if row.free_tier is not None and row.free_tier.quantity is not None:
        price += f" (free {_text(row.free_tier.quantity)} {row.free_tier.unit})"
    return price


def _yaml_value(row: RateRecord, field: str) -> Any:
    value = getattr(row, field)
    if field == "price_usd":
        return _text(value)
    if field == "tiers":
        if not value:
            return None
        return [
            {"from": _text(t.start), "to": _text(t.end), "price_usd": _text(t.price_usd)}
            for t in value
        ]
    if field == "free_tier":
        return None if value is None else value.model_dump(mode="json", exclude_none=True)
    if field == "verified_on":
        return value  # a date; YAML writes it unquoted and reads it back as a date
    return value


def read_rate_file(path: Path) -> tuple[str, dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    if HEADER_SPLIT in text:
        head, body = text.split(HEADER_SPLIT, 1)
        return head + "\n", yaml.safe_load("rates:\n" + body)
    return "", yaml.safe_load(text)


def write_rate_file(path: Path, head: str, data: dict[str, Any]) -> None:
    body = yaml.safe_dump(data, sort_keys=False, width=100, allow_unicode=True)
    path.write_text(head + body, encoding="utf-8")


def apply_catalog(
    rates_dir: Path, catalog: list[RateRecord], *, write: bool = True
) -> tuple[list[Change], list[str]]:
    """Price ``prefer: catalog`` rows from ``catalog`` and write them back to their files.

    Returns the rows whose price changed and the builder's notes (rows it could not match).
    A row whose price and free tier are unchanged keeps its old verification stamp, so a
    weekly refresh only touches rows Google actually repriced.
    """
    before = {r.id: r for r in load_curated(rates_dir)}
    priced, notes = price_from_catalog(list(before.values()), catalog)
    updated = {r.id: r for r in priced if r.sku_id and r != before[r.id]}

    changes: list[Change] = []
    for path in sorted(rates_dir.glob("*.yaml")):
        if path.name in NOT_CURATED:
            continue
        head, data = read_rate_file(path)
        dirty = False
        for raw in data["rates"]:
            new = updated.get(raw["id"])
            if new is None:
                continue
            old = before[raw["id"]]
            if describe(old) == describe(new) and old.sku_id == new.sku_id:
                continue  # same price: keep the earlier verification date
            for field in WRITTEN_FIELDS:
                raw[field] = _yaml_value(new, field)
            changes.append(Change(new.id, describe(old), describe(new), new.sku_id))
            dirty = True
        if dirty and write:
            write_rate_file(path, head, data)
    return changes, notes


def uncovered_models(
    catalog: list[RateRecord], curated: list[RateRecord], spec: ModelSkus
) -> list[str]:
    """Model names found in the catalog's token SKUs that no curated row prices.

    A name counts as priced when any of its SKUs is the match of a curated row's
    ``catalog_match``. Names matching ``spec.ignore`` were left out on purpose.
    """
    patterns = [re.compile(p) for p in spec.patterns]
    ignore = [re.compile(p) for p in spec.ignore]

    def name_of(sku: RateRecord) -> str | None:
        if sku.service != spec.service or not sku.description:
            return None
        for pattern in patterns:
            found = pattern.match(sku.description)
            if found:
                return found.group("model").strip()
        return None

    names: dict[str, str] = {}  # sku id -> model name
    for sku in catalog:
        name = name_of(sku)
        if name is not None and sku.sku_id:
            names[sku.sku_id] = name
    covered = {
        names[sku.sku_id]
        for row in curated
        if row.catalog_match is not None
        for sku in match_catalog(row, catalog)
        if sku.sku_id in names
    }
    return sorted(
        name
        for name in set(names.values())
        if name not in covered and not any(p.search(name) for p in ignore)
    )
