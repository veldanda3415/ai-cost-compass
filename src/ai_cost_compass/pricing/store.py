"""Runtime rate store: reads the bundled snapshot (never the network)."""

from __future__ import annotations

import fnmatch
import json
from datetime import date, timedelta
from functools import cache
from importlib.resources import files
from pathlib import Path

from ai_cost_compass.pricing.models import RateRecord, Snapshot


class RateNotFound(LookupError):
    def __init__(self, rate_id: str, as_of: date, context: str | None = None) -> None:
        self.rate_id = rate_id
        self.as_of = as_of
        self.context = context
        where = f" (needed by {context})" if context else ""
        super().__init__(f"no rate {rate_id!r} in effect on {as_of.isoformat()}{where}")


class RateStore:
    """Date-aware lookups over one snapshot."""

    def __init__(self, snapshot: Snapshot) -> None:
        self.snapshot = snapshot
        self._by_id: dict[str, list[RateRecord]] = {}
        for row in snapshot.rates:
            self._by_id.setdefault(row.id, []).append(row)
        self._catalog_by_sku = {row.sku_id: row for row in snapshot.catalog if row.sku_id}
        self._bands: dict[str, set[str]] = {}
        for row in snapshot.rates:
            if row.family == "model_tokens" and row.model and row.dimension == "input":
                self._bands.setdefault(row.model, set()).add(row.context_band)
        self._catalog_by_id = {row.id: row for row in snapshot.catalog}

    @property
    def snapshot_date(self) -> date:
        return self.snapshot.snapshot_date

    def get_rate(self, rate_id: str, as_of: date, context: str | None = None) -> RateRecord:
        """The row whose ``effective_from <= as_of < effective_to``. Never falls back."""
        for row in self._by_id.get(rate_id, []):
            if row.in_effect(as_of):
                return row
        catalog_row = self._catalog_by_id.get(rate_id)
        if catalog_row is not None and catalog_row.in_effect(as_of):
            return catalog_row
        raise RateNotFound(rate_id, as_of, context)

    def has_rate(self, rate_id: str, as_of: date) -> bool:
        try:
            self.get_rate(rate_id, as_of)
        except RateNotFound:
            return False
        return True

    def find_rates(self, pattern: str) -> list[RateRecord]:
        """Rows whose id matches a shell-style pattern such as ``gcp.model.*.input.*``."""
        return [row for row in self.snapshot.rates if fnmatch.fnmatchcase(row.id, pattern)]

    def models(self) -> list[str]:
        """Model ids priced in the snapshot (the ``model`` dropdown's values)."""
        return sorted(
            {r.model for r in self.snapshot.rates if r.family == "model_tokens" and r.model}
        )

    def model_bands(self, model: str) -> tuple[str, str] | None:
        """The short and long context bands a model's input is priced in, such as
        ``("le_200k", "gt_200k")``, or None when its price does not depend on prompt length."""
        short = sorted(b for b in self._bands.get(model, set()) if b.startswith("le_"))
        if not short:
            return None
        return short[0], "gt_" + short[0].removeprefix("le_")

    def upcoming_changes(
        self, ids: list[str] | set[str], as_of: date, days: int = 90
    ) -> list[RateRecord]:
        """Rows for these ids whose ``effective_from`` or ``effective_to`` falls within
        ``(as_of, as_of + days]``."""
        end = as_of + timedelta(days=days)
        out = []
        for rate_id in sorted(set(ids)):
            for row in self._by_id.get(rate_id, []):
                for boundary in (row.effective_from, row.effective_to):
                    if boundary is not None and as_of < boundary <= end:
                        out.append(row)
                        break
        return out

    def catalog_skus(self) -> list[RateRecord]:
        return list(self.snapshot.catalog)

    def catalog_sku(self, sku_id: str) -> RateRecord | None:
        return self._catalog_by_sku.get(sku_id)


def read_snapshot(path: str | Path) -> Snapshot:
    return Snapshot.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))


@cache
def _bundled() -> RateStore:
    text = files("ai_cost_compass").joinpath("data", "snapshot.json").read_text(encoding="utf-8")
    return RateStore(Snapshot.model_validate(json.loads(text)))


@cache
def _from_path(path: str) -> RateStore:
    return RateStore(read_snapshot(path))


def load_snapshot(path: str | Path | None = None) -> RateStore:
    """The bundled snapshot by default, or one read from ``path``. Cached, read-only."""
    if path is None:
        return _bundled()
    return _from_path(str(Path(path).resolve()))
