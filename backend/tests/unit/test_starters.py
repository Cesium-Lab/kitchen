"""Bundled starter data and ingredient-name matching (no database)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.services import starters
from app.services.units import UNITS


def test_bundled_starters_load_and_are_consistent() -> None:
    data = starters.starters()
    assert len(data) == 42
    for recipe in data.values():
        assert Decimal(recipe.base_servings) > 0
        assert recipe.instructions.startswith("1. ")
        assert recipe.attribution
        for ing in recipe.ingredients:
            assert (ing.quantity is None) == (ing.unit is None), (recipe.slug, ing.label)
            if ing.quantity is not None:
                assert Decimal(ing.quantity) > 0
                assert ing.unit in UNITS
            for link in ing.links:
                assert link in data
    tacos = data["carne-asada-tacos-with-habanero-sauce"]
    sauce = next(i for i in tacos.ingredients if i.label == "habanero sauce")
    assert sauce.links == ("tomato-free-habanero-hot-sauce", "roasted-tomato-habanero-salsa")
    assert "snack" in data["peanut-butter-banana-and-cinnamon-toast"].tags
    assert "snack" not in data["lemon-rice-with-toasted-peanuts"].tags
    assert data["salmon-musubi-or-onigiri"].yield_text == "6 rice balls"
    tacos_flavors = data["carne-asada-tacos-with-habanero-sauce"]
    assert (tacos_flavors.cuisine, tacos_flavors.flavors) == ("Mexican", ("charred", "citrusy"))
    assert data["spicy-grilled-pork"].flavors == ("spicy", "sweet")  # "sweet heat"
    assert data["bulgogi-bowls-with-onions-and-mushrooms"].cuisine == "Korean BBQ"


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("garlic cloves", "garlic clove"),
        ("Roma tomatoes", "roma tomato"),
        ("curry leaves", "curry leaf"),
        ("scallions", "scallion"),
        ("berries", "berry"),
        ("glass", "glass"),
    ],
)
def test_normalise(label: str, expected: str) -> None:
    assert starters.normalise(label) == expected


def test_candidates_go_from_specific_to_general() -> None:
    assert starters.candidates("light soy sauce") == ["light soy sauce", "soy sauce", "sauce"]
    assert "garlic" in starters.candidates("minced garlic cloves")
    assert "beef" in starters.candidates("ground lamb or beef")


def test_match_product_prefers_the_most_specific_name() -> None:
    products = [("Soy sauce", "soy"), ("Sauce", "sauce"), ("Garlic", "garlic"), ("Tomatoes", "tom")]
    assert starters.match_product("light soy sauce", products) == ("soy", "partial")
    assert starters.match_product("Soy Sauce", products) == ("soy", "exact")
    assert starters.match_product("minced garlic cloves", products) == ("garlic", "partial")
    assert starters.match_product("Roma tomatoes", products) == ("tom", "partial")
    assert starters.match_product("tahini", products) is None


def test_staples() -> None:
    assert starters.is_staple("Salt")
    assert starters.is_staple("neutral oil")
    assert not starters.is_staple("sesame oil")


def test_search() -> None:
    assert [r.slug for r in starters.search("TINGA", None)] == ["chicken-tinga-quesadillas"]
    assert all("sauce" in r.tags for r in starters.search(None, "sauce"))
    assert any(r.slug == "keema-matar" for r in starters.search("peas", None))
