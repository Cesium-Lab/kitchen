"""Bundled starter recipes and ingredient-name matching (spec §3.5; owner decisions D42).

Starters come from ``app/data/starter_recipes.json`` (generated from
``docs/RECIPE_WISHLIST.md`` by ``scripts/wishlist_to_starters.py``). They are read-only
templates, never household data, and are copied into ``recipes`` on request.

Matching (until the common-items list exists, Checkpoint 8): an ingredient label
matches a saved product whose normalised name equals one of the label's candidates.
Candidates are the whole label, then shorter tails of it ("light soy sauce" → "soy sauce"
→ "sauce"), also with counting nouns removed ("garlic cloves" → "garlic"). Normalising
lower-cases, drops punctuation and makes simple plurals singular. A match is a
suggestion: copying a recipe shows every match for the user to confirm.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from decimal import Decimal
from functools import cache
from importlib import resources
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.units import InputUnit

# Unmatched starter ingredients count as missing, except these basics (D42).
STAPLES = frozenset({"salt", "pepper", "black pepper", "water", "oil", "neutral oil"})
COUNT_NOUNS = frozenset({"clove", "stalk", "slice", "sheet", "piece", "can"})


class StarterIngredient(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=120)
    quantity: str | None = None
    unit: InputUnit | None = None
    optional: bool = False
    links: tuple[str, ...] = ()


class StarterRecipe(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slug: str = Field(pattern=r"^[a-z0-9-]{1,80}$")
    title: str = Field(min_length=1, max_length=120)
    description: str | None = None
    cuisine: str
    flavors: tuple[str, ...] = ()
    tags: tuple[str, ...]
    base_servings: str
    yield_text: str | None = None
    total_minutes: int | None = None
    ingredients: tuple[StarterIngredient, ...] = Field(min_length=1)
    instructions: str
    references: tuple[str, ...] = ()
    attribution: str


class StarterFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    source: str
    recipes: tuple[StarterRecipe, ...]


@cache
def starters() -> dict[str, StarterRecipe]:
    raw = resources.files("app.data").joinpath("starter_recipes.json").read_text("utf-8")
    parsed = StarterFile.model_validate(json.loads(raw))
    result = {r.slug: r for r in parsed.recipes}
    for recipe in result.values():
        Decimal(recipe.base_servings)  # validated numeric
        for ing in recipe.ingredients:
            for link in ing.links:
                if link not in result:
                    raise ValueError(f"{recipe.slug}: unknown linked starter {link}")
    return result


def get_starter(slug: str) -> StarterRecipe | None:
    return starters().get(slug)


# ---- name matching ----------------------------------------------------------------------


def _singular(word: str) -> str:
    if len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("leaves"):
        return word[:-6] + "leaf"
    if word.endswith(("oes", "ches", "shes", "xes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def words(text: str) -> list[str]:
    return [_singular(w) for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())]


def normalise(text: str) -> str:
    return " ".join(words(text))


def candidates(label: str) -> list[str]:
    """Longest first: the whole label, then shorter tails; again without count nouns.
    'X or Y' labels try each alternative."""
    out: list[str] = []
    alternatives = [label, *re.split(r"\s+or\s+", label)] if " or " in label else [label]
    for text in alternatives:
        tokens = words(text)
        for variant in (tokens, [t for t in tokens if t not in COUNT_NOUNS]):
            for start in range(len(variant)):
                tail = " ".join(variant[start:])
                if tail and tail not in out:
                    out.append(tail)
    return out


def is_staple(label: str) -> bool:
    return normalise(label) in STAPLES


MatchKind = Literal["exact", "partial"]


def match_product[P](label: str, products: Sequence[tuple[str, P]]) -> tuple[P, MatchKind] | None:
    """Return the best product (by its name) for an ingredient label, if any."""
    index: dict[str, P] = {}
    for name, product in products:
        index.setdefault(normalise(name), product)
    for position, candidate in enumerate(candidates(label)):
        found = index.get(candidate)
        if found is not None:
            return found, "exact" if position == 0 else "partial"
    return None


def search(query: str | None, tag: str | None) -> list[StarterRecipe]:
    result: Iterable[StarterRecipe] = starters().values()
    if tag:
        result = [r for r in result if tag in r.tags]
    if query:
        needle = query.strip().lower()
        result = [
            r
            for r in result
            if needle in r.title.lower() or any(needle in i.label.lower() for i in r.ingredients)
        ]
    return sorted(result, key=lambda r: r.title.lower())
