from decimal import Decimal

import pytest

from ai_cost_compass import units
from ai_cost_compass.units import UnitError, convert


def test_tokens_to_millions() -> None:
    assert units.tokens_to_millions(Decimal(2_500_000)) == Decimal("2.5")


def test_gib_and_gb() -> None:
    assert units.gib_to_gb(Decimal(1)) == Decimal("1.073741824")
    assert units.gb_to_gib(units.gib_to_gb(Decimal(7))) == Decimal(7)
    assert convert(Decimal(1), "GiB", "GB") == Decimal("1.073741824")


def test_bytes_to_tib_and_gib() -> None:
    assert units.bytes_to_tib(Decimal(2**40)) == 1
    assert units.bytes_to_gib(Decimal(2**31)) == 2
    assert units.gib_to_tib(Decimal(512)) == Decimal("0.5")


def test_seconds_to_hours() -> None:
    assert units.seconds_to_hours(Decimal(5400)) == Decimal("1.5")
    assert convert(Decimal(7200), "vcpu_seconds", "vcpu_hours") == 2
    assert convert(Decimal(1), "gib_hours", "gib_seconds") == 3600


def test_requests_to_millions() -> None:
    assert units.requests_to_millions(Decimal(3_000_000)) == 3
    assert convert(Decimal(2), "million_requests", "requests") == 2_000_000
    assert convert(Decimal(1), "million_spans", "spans") == 1_000_000
    assert units.count_to_thousands(Decimal(1500)) == Decimal("1.5")


def test_same_unit_passes_through() -> None:
    assert convert(Decimal(3), "seats", "seats") == 3


def test_cross_dimension_conversion_fails() -> None:
    with pytest.raises(UnitError):
        convert(Decimal(1), "GiB", "hours")
    with pytest.raises(UnitError):
        convert(Decimal(1), "seats", "zones")
