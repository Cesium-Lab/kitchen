"""Decimal-string quantity types shared by request models (never floats)."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

from app.services.units import UnitError, parse_quantity


def _positive_quantity(value: str) -> str:
    try:
        parse_quantity(value)
    except UnitError as exc:
        raise ValueError(str(exc)) from exc
    return value


def _non_negative_quantity(value: str) -> str:
    # The pattern already guarantees digits; zero is allowed (correct to empty).
    return value if Decimal(value) == 0 else _positive_quantity(value)


def _fraction(value: str) -> str:
    if not Decimal(0) < Decimal(value) < Decimal(1):
        raise ValueError("remaining_fraction must be between 0 and 1")
    return value


QuantityStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=24, pattern=r"^\d+(\.\d+)?$"),
    AfterValidator(_positive_quantity),
]
TargetQuantityStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=24, pattern=r"^\d+(\.\d+)?$"),
    AfterValidator(_non_negative_quantity),
]
