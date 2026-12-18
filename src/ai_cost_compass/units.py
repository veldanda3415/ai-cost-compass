"""Named unit conversions. Everything is ``Decimal``.

Units are grouped by dimension; a quantity converts only within its dimension. Count units
(requests, queries, seats, ...) convert only to themselves; ``unit_size`` on a rate row
handles "per 1,000" or "per 1,000,000".
"""

from __future__ import annotations

from decimal import Decimal

KB = Decimal(1000)
MB = KB * 1000
GB = MB * 1000
TB = GB * 1000
KIB = Decimal(1024)
MIB = KIB * 1024
GIB = MIB * 1024
TIB = GIB * 1024
GIB_PER_GB = GB / GIB  # 1 GB = 0.931322574615478515625 GiB
GB_PER_GIB = GIB / GB  # 1 GiB = 1.073741824 GB
SECONDS_PER_HOUR = Decimal(3600)
MILLION = Decimal(1_000_000)
THOUSAND = Decimal(1000)


class UnitError(ValueError):
    pass


# unit -> (dimension, factor to the dimension's base unit)
_UNITS: dict[str, tuple[str, Decimal]] = {
    # data size, base: bytes
    "bytes": ("data", Decimal(1)),
    "KB": ("data", KB),
    "MB": ("data", MB),
    "GB": ("data", GB),
    "TB": ("data", TB),
    "KiB": ("data", KIB),
    "MiB": ("data", MIB),
    "GiB": ("data", GIB),
    "TiB": ("data", TIB),
    # data stored for a month, base: byte-months
    "GB_month": ("data_month", GB),
    "GiB_month": ("data_month", GIB),
    "TiB_month": ("data_month", TIB),
    # time, base: seconds
    "seconds": ("time", Decimal(1)),
    "minutes": ("time", Decimal(60)),
    "hours": ("time", SECONDS_PER_HOUR),
    "vcpu_seconds": ("vcpu_time", Decimal(1)),
    "vcpu_hours": ("vcpu_time", SECONDS_PER_HOUR),
    "gib_seconds": ("memory_time", Decimal(1)),
    "gib_hours": ("memory_time", SECONDS_PER_HOUR),
    # counts that come in millions
    "requests": ("requests", Decimal(1)),
    "million_requests": ("requests", MILLION),
    "queries": ("queries", Decimal(1)),
    "million_queries": ("queries", MILLION),
    "spans": ("spans", Decimal(1)),
    "million_spans": ("spans", MILLION),
    "tokens": ("tokens", Decimal(1)),
    "million_tokens": ("tokens", MILLION),
}


def convert(quantity: Decimal, from_unit: str, to_unit: str) -> Decimal:
    """Convert ``quantity`` from one unit to another of the same dimension."""
    if from_unit == to_unit:
        return quantity
    try:
        from_dim, from_factor = _UNITS[from_unit]
        to_dim, to_factor = _UNITS[to_unit]
    except KeyError as exc:
        raise UnitError(f"cannot convert {from_unit!r} to {to_unit!r}") from exc
    if from_dim != to_dim:
        raise UnitError(f"cannot convert {from_unit!r} ({from_dim}) to {to_unit!r} ({to_dim})")
    return quantity * from_factor / to_factor


def tokens_to_millions(tokens: Decimal) -> Decimal:
    return tokens / MILLION


def gib_to_gb(gib: Decimal) -> Decimal:
    return gib * GB_PER_GIB


def gb_to_gib(gb: Decimal) -> Decimal:
    return gb * GIB_PER_GB


def bytes_to_gib(n_bytes: Decimal) -> Decimal:
    return n_bytes / GIB


def bytes_to_tib(n_bytes: Decimal) -> Decimal:
    return n_bytes / TIB


def gib_to_tib(gib: Decimal) -> Decimal:
    return gib / KIB


def seconds_to_hours(seconds: Decimal) -> Decimal:
    return seconds / SECONDS_PER_HOUR


def requests_to_millions(requests: Decimal) -> Decimal:
    return requests / MILLION


def count_to_thousands(count: Decimal) -> Decimal:
    return count / THOUSAND
