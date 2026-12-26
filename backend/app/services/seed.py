"""Idempotent synthetic demo data for development and tests only (spec §4.4)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, Location, Product

DEMO_LOCATIONS: tuple[tuple[str, str], ...] = (
    ("Fridge", "fridge"),
    ("Freezer", "freezer"),
    ("Pantry", "pantry"),
    ("Counter", "counter"),
)
DEMO_CATEGORIES: tuple[str, ...] = (
    "Dairy & eggs",
    "Produce",
    "Grains & baking",
    "Frozen",
    "Drinks",
)
# (name, base unit, category, default location). No barcodes: never fabricate GTINs.
DEMO_PRODUCTS: tuple[tuple[str, str, str, str], ...] = (
    ("Whole milk", "ml", "Dairy & eggs", "Fridge"),
    ("Eggs", "each", "Dairy & eggs", "Fridge"),
    ("Plain yogurt", "g", "Dairy & eggs", "Fridge"),
    ("Bananas", "each", "Produce", "Counter"),
    ("Rolled oats", "g", "Grains & baking", "Pantry"),
    ("All-purpose flour", "g", "Grains & baking", "Pantry"),
    ("Frozen peas", "g", "Frozen", "Freezer"),
    ("Ground coffee", "g", "Drinks", "Pantry"),
)


@dataclass(frozen=True)
class SeedResult:
    locations_created: int
    categories_created: int
    products_created: int


def _find_by_name[T: (Location, Category, Product)](
    db: Session, model: type[T], household_id: uuid.UUID, name: str
) -> T | None:
    return db.scalar(
        select(model).where(
            model.household_id == household_id, func.lower(model.name) == name.lower()
        )
    )


def seed_demo(db: Session, household_id: uuid.UUID) -> SeedResult:
    created = {"locations": 0, "categories": 0, "products": 0}
    locations: dict[str, Location] = {}
    for name, kind in DEMO_LOCATIONS:
        location = _find_by_name(db, Location, household_id, name)
        if location is None:
            location = Location(household_id=household_id, name=name, kind=kind)
            db.add(location)
            created["locations"] += 1
        locations[name] = location
    categories: dict[str, Category] = {}
    for name in DEMO_CATEGORIES:
        category = _find_by_name(db, Category, household_id, name)
        if category is None:
            category = Category(household_id=household_id, name=name)
            db.add(category)
            created["categories"] += 1
        categories[name] = category
    db.flush()
    for name, unit, category_name, location_name in DEMO_PRODUCTS:
        if _find_by_name(db, Product, household_id, name) is None:
            db.add(
                Product(
                    household_id=household_id,
                    name=name,
                    base_unit=unit,
                    category_id=categories[category_name].id,
                    default_location_id=locations[location_name].id,
                    source="manual",
                )
            )
            created["products"] += 1
    db.flush()
    return SeedResult(created["locations"], created["categories"], created["products"])
