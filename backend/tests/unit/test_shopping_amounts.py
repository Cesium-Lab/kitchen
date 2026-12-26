"""Shopping amount conversion and display (no database)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.errors import ApiError
from app.models import Product
from app.services.shopping import amount_out, to_canonical


def product(base_unit: str, package: str | None = None) -> Product:
    return Product(
        name="P",
        base_unit=base_unit,
        package_quantity=Decimal(package) if package else None,
    )


def test_packages_convert_through_package_size() -> None:
    assert to_canonical("1.5", "package", product("g", "500")) == (Decimal("750.000000"), "g")


def test_free_text_uses_the_unit_dimension() -> None:
    assert to_canonical("2", "lb", None) == (Decimal("907.184740"), "g")
    assert to_canonical("1", "cup", None)[1] == "ml"


@pytest.mark.parametrize(
    ("quantity", "unit", "prod"),
    [
        ("1", "package", None),
        ("1", "package", product("g")),
        ("1", "lb", product("each")),
        ("0", "each", None),
        ("1.1234567", "each", None),
    ],
)
def test_rejected_amounts(quantity: str, unit: str, prod: Product | None) -> None:
    with pytest.raises(ApiError) as caught:
        to_canonical(quantity, unit, prod)
    assert caught.value.status_code == 422


def test_display_in_chosen_unit() -> None:
    shown = amount_out(Decimal("1500"), "ml", "l", None)
    assert (shown.quantity, shown.display_quantity, shown.display_unit) == (
        "1500.000000",
        "1.5",
        "l",
    )
    packages = amount_out(Decimal("24"), "each", "package", product("each", "12"))
    assert (packages.display_quantity, packages.display_unit) == ("2", "package")
    assert amount_out(Decimal("1000"), "g", "g", None).display_quantity == "1000"


def test_display_falls_back_to_base_unit() -> None:
    no_size = amount_out(Decimal("24"), "each", "package", product("each"))
    assert (no_size.display_quantity, no_size.display_unit) == ("24", "each")
    mismatch = amount_out(Decimal("5"), "each", "lb", None)
    assert (mismatch.display_quantity, mismatch.display_unit) == ("5", "each")
