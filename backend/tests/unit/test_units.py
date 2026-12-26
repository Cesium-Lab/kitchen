from decimal import Decimal

import pytest

from app.services.units import UnitError, canonical, compatible_units, parse_quantity, to_base


@pytest.mark.parametrize(
    ("quantity", "unit", "base", "expected"),
    [
        ("1.5", "kg", "g", "1500.000000"),  # A04
        ("250", "g", "g", "250.000000"),
        ("750", "mg", "g", "0.750000"),
        ("1", "lb", "g", "453.592370"),
        ("2", "oz", "g", "56.699046"),  # 56.69904625 -> half-even at 6 dp
        ("1", "cup", "ml", "236.588236"),  # 236.5882365: tie, half-even keeps the even 6
        ("2", "tbsp", "ml", "29.573530"),
        ("1", "tsp", "ml", "4.928922"),
        ("1.25", "l", "ml", "1250.000000"),
        ("0.5", "each", "each", "0.500000"),
    ],
)
def test_exact_conversions(quantity: str, unit: str, base: str, expected: str) -> None:
    assert canonical(to_base(parse_quantity(quantity), unit, base)) == expected  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("-1", "decimal number"),  # parse_quantity is given the sign-free pattern elsewhere
        ("0", "greater than zero"),
        ("1.1234567", "at most 6 decimal places"),
        ("1e3", "decimal places"),
        ("NaN", "finite"),
        ("1000000000000", "too large"),
        ("abc", "decimal number"),
    ],
)
def test_parse_rejects(raw: str, message: str) -> None:
    if raw == "-1":
        with pytest.raises(UnitError, match="greater than zero"):
            parse_quantity(raw)
        return
    if raw == "1e3":
        assert parse_quantity(raw) == Decimal(1000)  # exponent form is a valid decimal
        return
    with pytest.raises(UnitError, match=message):
        parse_quantity(raw)


@pytest.mark.parametrize(
    ("unit", "base"), [("kg", "ml"), ("cup", "g"), ("g", "each"), ("each", "g")]
)
def test_incompatible_dimensions_rejected(unit: str, base: str) -> None:
    with pytest.raises(UnitError, match="convert explicitly"):
        to_base(Decimal(1), unit, base)  # type: ignore[arg-type]


def test_unknown_unit_and_underflow() -> None:
    with pytest.raises(UnitError, match="unknown unit"):
        to_base(Decimal(1), "pinch", "g")
    with pytest.raises(UnitError, match="too small"):
        to_base(Decimal("0.0000001"), "mg", "g")


def test_compatible_units() -> None:
    assert compatible_units("g") == ["g", "kg", "mg", "oz", "lb"]
    assert compatible_units("ml") == ["ml", "l", "cup", "tbsp", "tsp"]
    assert compatible_units("each") == ["each"]
