"""Build-time client for the public Cloud Billing Catalog API.

This is the ONLY module in the package that may use the network, and it is only called from
``scripts/build_snapshot.py``. The engine, MCP server and HTTP app never import it.

API: https://cloud.google.com/billing/docs/reference/rest/v1/services
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import yaml
from pydantic import BaseModel, ConfigDict, Field

from ai_cost_compass.pricing.models import PriceTier, RateRecord

API_ROOT = "https://cloudbilling.googleapis.com/v1"
KEY_ENV = "GCP_PRICING_API_KEY"
RETRY_STATUS = {429, 500, 502, 503, 504}

# Billing Catalog usage units -> the unit names the engine uses (see units.py).
USAGE_UNITS = {
    "GiBy": "GiB",
    "GBy": "GB",
    "TiBy": "TiB",
    "MiBy": "MiB",
    "GiBy.mo": "GiB_month",
    "GBy.mo": "GB_month",
    "TiBy.mo": "TiB_month",
    "h": "hours",
    "s": "seconds",
    "min": "minutes",
    "GiBy.h": "gib_hours",
    "GiBy.s": "gib_seconds",
    "count": "count",
}


class CatalogError(RuntimeError):
    pass


class CatalogKeyMissing(CatalogError):
    pass


class ModelSkus(BaseModel):
    """How to find model token SKUs in the catalog (see refresh.uncovered_models)."""

    model_config = ConfigDict(extra="forbid")

    service: str
    patterns: list[str]
    ignore: list[str] = Field(default_factory=list)


class AllowList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    services: list[str]
    regions: list[str] = Field(default_factory=lambda: ["us-central1", "global", "us"])
    model_skus: ModelSkus | None = None


def load_allow_list(path: Path) -> AllowList:
    return AllowList.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def _money(price: dict[str, Any]) -> Decimal:
    units = Decimal(str(price.get("units", "0") or "0"))
    nanos = Decimal(int(price.get("nanos", 0) or 0)) / Decimal(1_000_000_000)
    return units + nanos


def sku_to_rate(sku: dict[str, Any], service_id: str, built_on: date) -> RateRecord | None:
    """Turn one SKU into a catalog ``RateRecord`` (None when it has no usable price)."""
    infos = sku.get("pricingInfo") or []
    if not infos:
        return None
    expression = infos[0].get("pricingExpression") or {}
    rates = sorted(
        expression.get("tieredRates") or [],
        key=lambda r: Decimal(str(r.get("startUsageAmount", 0))),
    )
    if not rates:
        return None
    usage_unit = expression.get("usageUnit", "count")
    unit = USAGE_UNITS.get(usage_unit, usage_unit)

    price_usd: Decimal | None
    tiers: list[PriceTier] | None
    if len(rates) == 1:
        price_usd, tiers = _money(rates[0].get("unitPrice", {})), None
    else:
        price_usd = None
        tiers = []
        for i, rate in enumerate(rates):
            end = rates[i + 1].get("startUsageAmount") if i + 1 < len(rates) else None
            tiers.append(
                PriceTier.model_validate(
                    {
                        "from": rate.get("startUsageAmount", 0),
                        "to": end,
                        "price_usd": _money(rate.get("unitPrice", {})),
                    }
                )
            )

    category = sku.get("category") or {}
    sku_id = sku["skuId"]
    return RateRecord(
        id=f"gcp.catalog.{sku_id}",
        provider="gcp",
        family="extra",
        product=category.get("serviceDisplayName", ""),
        dimension=category.get("usageType", "usage") or "usage",
        unit=unit,
        unit_size=Decimal(1),
        price_usd=price_usd,
        tiers=tiers,
        source_url=f"{API_ROOT}/services/{service_id}/skus",
        verified_on=built_on,
        verified_by="cloud-billing-catalog",
        notes=(
            f"Billing Catalog SKU {sku_id}; usage unit {usage_unit} "
            f"({expression.get('usageUnitDescription', '')}); "
            f"effective {infos[0].get('effectiveTime', 'unknown')}"
        ),
        origin="catalog",
        sku_id=sku_id,
        service=category.get("serviceDisplayName"),
        description=sku.get("description"),
        regions=list(sku.get("serviceRegions") or []),
    )


class CatalogClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 30.0,
        max_retries: int = 4,
        backoff: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get(KEY_ENV)
        if not key:
            raise CatalogKeyMissing(
                f"{KEY_ENV} is not set. Create an API key restricted to the Cloud Billing API "
                f"and export it, or build offline with --offline."
            )
        self._key = key
        self._client = httpx.Client(base_url=API_ROOT, timeout=timeout, transport=transport)
        self._max_retries = max_retries
        self._backoff = backoff
        self._sleep = sleep

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> CatalogClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        params = {**params, "key": self._key}
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.get(path, params=params)
            except httpx.TransportError as exc:
                if attempt == self._max_retries:
                    raise CatalogError(f"GET {path} failed: {exc}") from exc
            else:
                if response.status_code not in RETRY_STATUS:
                    if response.status_code >= 400:
                        raise CatalogError(
                            f"GET {path} returned {response.status_code}: {response.text[:200]}"
                        )
                    return response.json()
                if attempt == self._max_retries:
                    raise CatalogError(f"GET {path} returned {response.status_code} after retries")
            self._sleep(self._backoff * (2**attempt))
        raise CatalogError("unreachable")  # pragma: no cover

    def _paged(self, path: str, field: str, params: dict[str, str]) -> Iterator[dict[str, Any]]:
        token = ""
        while True:
            page_params = dict(params)
            if token:
                page_params["pageToken"] = token
            data = self._get(path, page_params)
            yield from data.get(field, [])
            token = data.get("nextPageToken", "")
            if not token:
                return

    def list_services(self) -> list[dict[str, Any]]:
        return list(self._paged("/services", "services", {"pageSize": "5000"}))

    def list_skus(self, service_id: str) -> list[dict[str, Any]]:
        return list(
            self._paged(
                f"/services/{service_id}/skus", "skus", {"currencyCode": "USD", "pageSize": "5000"}
            )
        )

    def fetch(self, allow: AllowList, built_on: date) -> tuple[list[RateRecord], list[str]]:
        """Catalog rows for allow-listed services in allowed regions, and the allow-listed
        services the catalog did not have."""
        wanted = set(allow.services)
        regions = set(allow.regions)
        found: set[str] = set()
        rows: list[RateRecord] = []
        for service in self.list_services():
            name = service.get("displayName", "")
            if name not in wanted:
                continue
            found.add(name)
            service_id = service.get("serviceId") or service["name"].split("/")[-1]
            for sku in self.list_skus(service_id):
                if regions and not regions.intersection(sku.get("serviceRegions") or []):
                    continue
                row = sku_to_rate(sku, service_id, built_on)
                if row is not None:
                    rows.append(row)
        rows.sort(key=lambda r: r.id)
        return rows, sorted(wanted - found)
