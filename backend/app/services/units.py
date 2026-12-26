"""Units and exact quantity conversion (spec §4.1).

Products store quantities in one base unit: ``each`` (count), ``g`` (mass) or ``ml``
(volume). Input units convert to the base unit by fixed factors; dimensions never mix.
There is no density, so grams never become millilitres and nothing becomes a count.

US kitchen measures follow the US customary definitions (owner choice, DECISIONS D18):
1 cup = 236.5882365 ml, 1 tbsp = 14.78676478125 ml, 1 tsp = 4.92892159375 ml,
1 oz (avoirdupois) = 28.349523125 g, 1 lb = 453.59237 g. These are exact by definition.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Literal

BaseUnit = Literal["each", "g", "ml"]
Dimension = Literal["count", "mass", "volume"]

SCALE = Decimal("0.000001")  # NUMERIC(18, 6)
MAX_QUANTITY = Decimal("999999999999")  # 10^12 - 1: NUMERIC(18, 6) has 12 integer digits
MAX_INPUT_DECIMALS = 6


@dataclass(frozen=True)
class UnitInfo:
    base: BaseUnit
    factor: Decimal  # base units per one of this unit
    label: str


UNITS: dict[str, UnitInfo] = {
    "each": UnitInfo("each", Decimal(1), "each"),
    "g": UnitInfo("g", Decimal(1), "g"),
    "kg": UnitInfo("g", Decimal(1000), "kg"),
    "mg": UnitInfo("g", Decimal("0.001"), "mg"),
    "oz": UnitInfo("g", Decimal("28.349523125"), "oz"),
    "lb": UnitInfo("g", Decimal("453.59237"), "lb"),
    "ml": UnitInfo("ml", Decimal(1), "ml"),
    "l": UnitInfo("ml", Decimal(1000), "L"),
    "cup": UnitInfo("ml", Decimal("236.5882365"), "cup"),
    "tbsp": UnitInfo("ml", Decimal("14.78676478125"), "tbsp"),
    "tsp": UnitInfo("ml", Decimal("4.92892159375"), "tsp"),
}
InputUnit = Literal["each", "g", "kg", "mg", "oz", "lb", "ml", "l", "cup", "tbsp", "tsp"]

DIMENSIONS: dict[BaseUnit, Dimension] = {"each": "count", "g": "mass", "ml": "volume"}


class UnitError(ValueError):
    """Bad quantity or unit. The message is safe to show to users."""


def parse_quantity(raw: str) -> Decimal:
    """Parse a positive decimal string with at most six decimal places."""
    try:
        value = Decimal(raw)
    except (InvalidOperation, TypeError) as exc:
        raise UnitError("quantity must be a decimal number such as 1.5") from exc
    if not value.is_finite():
        raise UnitError("quantity must be a finite number")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and -exponent > MAX_INPUT_DECIMALS:
        raise UnitError(f"quantity supports at most {MAX_INPUT_DECIMALS} decimal places")
    if value <= 0:
        raise UnitError("quantity must be greater than zero")
    if value > MAX_QUANTITY:
        raise UnitError("quantity is too large")
    return value


def compatible_units(base: BaseUnit) -> list[str]:
    return [name for name, info in UNITS.items() if info.base == base]


def to_base(quantity: Decimal, unit: str, base: BaseUnit) -> Decimal:
    """Convert to the product's base unit, rounded to six decimals (half-even)."""
    info = UNITS.get(unit)
    if info is None:
        raise UnitError(f"unknown unit {unit!r}")
    if info.base != base:
        raise UnitError(
            f"{info.label} measures {DIMENSIONS[info.base]}, but this product is tracked by "
            f"{DIMENSIONS[base]} ({base}); convert explicitly"
        )
    converted = (quantity * info.factor).quantize(SCALE, rounding=ROUND_HALF_EVEN)
    if converted <= 0:
        raise UnitError("quantity is too small to record")
    if converted > MAX_QUANTITY:
        raise UnitError("quantity is too large")
    return converted


def canonical(value: Decimal) -> str:
    """Six-decimal string used in API responses, e.g. '1500.000000'."""
    return str(value.quantize(SCALE))
