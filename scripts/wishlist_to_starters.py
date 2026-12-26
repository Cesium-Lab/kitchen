#!/usr/bin/env python3
"""Convert docs/RECIPE_WISHLIST.md into the bundled starter collection
(backend/app/data/starter_recipes.json). Owner decision D42: every wishlist entry ships
as a read-only starter recipe; source links are kept as references.

Run from the repository root:  python3 scripts/wishlist_to_starters.py
The output is committed and reviewed; re-run after editing the wishlist.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "RECIPE_WISHLIST.md"
OUTPUT = ROOT / "backend" / "app" / "data" / "starter_recipes.json"

UNICODE_FRACTIONS = {"¼": Fraction(1, 4), "½": Fraction(1, 2), "¾": Fraction(3, 4)}
UNITS = {
    "lb": "lb",
    "oz": "oz",
    "cup": "cup",
    "cups": "cup",
    "tbsp": "tbsp",
    "tsp": "tsp",
    "g": "g",
    "kg": "kg",
    "ml": "ml",
}
WORD_NUMBERS = {"fifteen-ounce": "15-oz"}
SNACK_RE = re.compile(r"\b(snack|toast)\b", re.IGNORECASE)
# Flavor and technique words recognised in a dish's tagline (D45). Synonyms map to one word.
FLAVOR_WORDS = (
    "charred", "citrusy", "smoky", "crisp", "tangy", "bold", "savory", "aromatic",
    "sticky", "gingery", "spicy", "numbing", "saucy", "rich", "glossy", "mild",
    "caramelized", "bright", "crunchy", "sweet", "nutty", "filling", "spiced",
)
FLAVOR_PHRASES = {
    "savory-sweet": ("sweet-savory",),
    "sweet-savory": ("sweet-savory",),
    "sweet heat": ("sweet", "spicy"),
    "black pepper": ("peppery",),
}
CUISINE_LABELS = {
    "Korean barbecue–style": "Korean BBQ",
    "Snacks and flexible pantry meals": "Pantry",
    "Dipping sauces": "Sauces",
}
CUISINE_TAGS = {
    "Mexican": "mexican",
    "Chinese": "chinese",
    "Japanese": "japanese",
    "Korean barbecue–style": "korean",
    "Indian": "indian",
    "Snacks and flexible pantry meals": "pantry",
    "Dipping sauces": "sauce",
}
QUICK_HINTS = ("fast", "quick")

TITLE_RE = re.compile(
    r"^(?P<indent>\s*)- \[[ x]\] (?:<a id=\"(?P<anchor>[^\"]+)\"></a>)?\*\*(?P<title>[^*]+)\*\*"
    r"(?: · (?P<tagline>[^—]+?))? — (?P<links>.*)$"
)
LINK_RE = re.compile(r"\[[^\]]*\]\((https?://[^)]+)\)")
INGREDIENT_LINK_RE = re.compile(r"\s*\((\[[^\]]*\]\(#[^)]+\)(?:\s*or\s*\[[^\]]*\]\(#[^)]+\))*)\)")
ANCHOR_RE = re.compile(r"\(#([^)]+)\)")
QTY_RE = re.compile(r"^(?P<num>\d+(?:[¼½¾])?|[¼½¾])(?:\s+|$)")


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def parse_number(token: str) -> Fraction:
    value = Fraction(0)
    digits = "".join(ch for ch in token if ch.isdigit())
    if digits:
        value += int(digits)
    for ch in token:
        if ch in UNICODE_FRACTIONS:
            value += UNICODE_FRACTIONS[ch]
    return value


def decimal_text(value: Fraction) -> str:
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return text or "0"


def flavors_of(tagline: str) -> list[str]:
    text = tagline.lower()
    found: list[str] = []
    for phrase, words in FLAVOR_PHRASES.items():
        if phrase in text:
            found.extend(words)
            text = text.replace(phrase, " ")
    for word in FLAVOR_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", text):
            found.append(word)
    return sorted(set(found))


def split_each(part: str) -> list[str]:
    """'1 tsp each cumin and ancho powder' -> ['1 tsp cumin', '1 tsp ancho powder']."""
    match = re.match(r"^(?P<amount>.+?) each (?P<rest>.+)$", part)
    if not match:
        return [part]
    names = re.split(r",\s*(?:and\s+)?|\s+and\s+", match.group("rest"))
    return [f"{match.group('amount')} {n.strip()}" for n in names if n.strip()]


def split_juice(part: str) -> list[str]:
    """'juice of 1 orange and 1 lime' -> ['1 orange (juice)', '1 lime (juice)']."""
    match = re.match(r"^juice of (.+)$", part)
    if not match:
        return [part]
    return [f"{p.strip()} (juice)" for p in match.group(1).split(" and ")]


def parse_ingredient(raw: str) -> dict[str, Any]:
    text = raw.strip().rstrip(".")
    links = ANCHOR_RE.findall(text)
    text = INGREDIENT_LINK_RE.sub("", text).strip()
    note: str | None = None
    optional = False
    if text.endswith(" (juice)"):
        text, note = text[: -len(" (juice)")], "juice"
    if text.startswith("up to "):
        text, optional = text[len("up to ") :], True
    for word, replacement in WORD_NUMBERS.items():
        text = text.replace(word, replacement)
    # Trailing qualifiers become notes.
    for marker in (" to taste", " as needed", " for frying", " plus ", " or package amount"):
        index = text.find(marker)
        if index > 0:
            extra = text[index:].strip()
            note = f"{note}; {extra}" if note else extra
            text = text[:index].strip()
    inch = re.match(r"^(\d+)-inch piece (.+)$", text)
    if inch:  # a size, not an amount we can measure
        size = f"{inch.group(1)}-inch piece"
        return {"label": inch.group(2), "note": f"{size}; {note}" if note else size,
                "quantity": None, "unit": None, "optional": optional, "links": links}
    if text.startswith("pinch of "):
        return {"label": text[len("pinch of ") :], "note": "pinch", "quantity": None,
                "unit": None, "optional": optional, "links": links}
    quantity: str | None = None
    unit: str | None = None
    match = QTY_RE.match(text)
    if match:
        quantity = decimal_text(parse_number(match.group("num")))
        text = text[match.end() :]
        piece = re.match(r"^(\d+-inch piece|15-oz cans?)\s+", text)
        first, _, rest = text.partition(" ")
        if first.lower() in UNITS and rest:
            unit = UNITS[first.lower()]
            text = rest
        elif re.match(r"^-inch piece\s+", text):
            # "2-inch piece ginger": a size, not an amount we can measure.
            size = f"{quantity}-inch piece"
            text = re.sub(r"^-inch piece\s+", "", text)
            note = f"{size}; {note}" if note else size
            quantity = None
        elif piece:
            note = f"{piece.group(1)}; {note}" if note else piece.group(1)
            text = text[piece.end() :]
            unit = "each"
        else:
            unit = "each"
    elif not text:
        raise ValueError(f"empty ingredient in {raw!r}")
    if quantity is not None and unit is None:
        unit = "each"
    return {
        "label": text.strip(),
        "note": note,
        "quantity": quantity,
        "unit": unit,
        "optional": optional,
        "links": links,
    }


def parse_ingredients(line: str) -> list[dict[str, Any]]:
    body = line.split("—", 1)[1].strip()
    # Split on ';' outside parentheses.
    parts: list[str] = []
    depth = 0
    current = ""
    for ch in body:
        depth += ch == "("
        depth -= ch == ")"
        if ch == ";" and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    parts.append(current)
    result: list[dict[str, Any]] = []
    for part in parts:
        for piece in split_juice(part.strip().rstrip(".")):
            for item in split_each(piece):
                result.append(parse_ingredient(item))
    return result


def parse_yield(text: str) -> tuple[str, str | None]:
    match = re.match(r"^(?P<num>[\d¼½¾]+)\s+servings?$", text)
    if match:
        return decimal_text(parse_number(match.group("num"))), None
    match = re.match(r"^(?P<num>\d+)\s+(?P<what>.+)$", text)
    if match:  # e.g. "6 rice balls"
        return match.group("num"), text
    return "1", text  # a sauce batch, e.g. "¾ cup"


def convert(markdown: str) -> list[dict[str, Any]]:
    recipes: list[dict[str, Any]] = []
    cuisine = ""
    current: dict[str, Any] | None = None
    in_method = False
    for line in markdown.splitlines():
        if line.startswith("## "):
            cuisine = line[3:].strip()
            continue
        title = TITLE_RE.match(line)
        if title:
            in_method = False
            name = title.group("title").strip()
            tagline = (title.group("tagline") or "").strip()
            slug = title.group("anchor") or slugify(name)
            sub = bool(title.group("indent"))
            parent = recipes[-1]["slug"] if sub and recipes else None
            while parent and recipes and any(r["slug"] == parent and r.get("parent") for r in recipes):
                parent = next(r["parent"] for r in recipes if r["slug"] == parent)
            tags = [CUISINE_TAGS.get(cuisine, slugify(cuisine))] if cuisine else []
            if sub or cuisine.lower().startswith("dipping"):
                tags.append("sauce")
            if SNACK_RE.search(f"{tagline} {name}"):
                tags.append("snack")
            if any(w in tagline.lower() for w in QUICK_HINTS):
                tags.append("quick")
            current = {
                "slug": slug,
                "title": name,
                "description": tagline or None,
                "cuisine": CUISINE_LABELS.get(cuisine, cuisine),
                "flavors": flavors_of(tagline),
                "tags": sorted(set(tags)),
                "base_servings": "1",
                "yield_text": None,
                "total_minutes": None,
                "ingredients": [],
                "instructions": [],
                "parent": parent,
                "references": LINK_RE.findall(title.group("links")),
                "attribution": "Cesium Kitchen starter version (docs/RECIPE_WISHLIST.md); "
                "source links are references only.",
            }
            recipes.append(current)
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("- **Yield**"):
            servings, yield_text = parse_yield(stripped.split("—", 1)[1].strip())
            current["base_servings"], current["yield_text"] = servings, yield_text
        elif stripped.startswith("- **Ingredients**"):
            current["ingredients"] = parse_ingredients(stripped)
        elif stripped.startswith("- **Method**"):
            in_method = True
        elif stripped.startswith("- **"):
            in_method = False  # e.g. the buy-or-make example note
        elif in_method and re.match(r"^\d+\.\s", stripped):
            current["instructions"].append(re.sub(r"^\d+\.\s+", "", stripped))
    for recipe in recipes:
        recipe["instructions"] = "\n".join(
            f"{i}. {step}" for i, step in enumerate(recipe["instructions"], start=1)
        )
        recipe.pop("parent")
    return recipes


def main() -> int:
    recipes = convert(SOURCE.read_text(encoding="utf-8"))
    slugs = [r["slug"] for r in recipes]
    if len(set(slugs)) != len(slugs):
        print("duplicate slugs", file=sys.stderr)
        return 1
    known = set(slugs)
    for recipe in recipes:
        for ing in recipe["ingredients"]:
            missing = [link for link in ing["links"] if link not in known]
            if missing:
                print(f"{recipe['slug']}: unknown links {missing}", file=sys.stderr)
                return 1
        if not recipe["ingredients"] or not recipe["instructions"]:
            print(f"{recipe['slug']}: missing ingredients or method", file=sys.stderr)
            return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "source": "docs/RECIPE_WISHLIST.md", "recipes": recipes}
    OUTPUT.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(recipes)} starter recipes to {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
