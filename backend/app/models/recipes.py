"""Recipes (Checkpoint 5): household recipes, ingredients and cook records
(spec §3.4, §3.5, §4.2).

Ingredient amounts are stored as entered (quantity + input unit), and converted to a
product's base unit only when previewing or cooking. A unit from another dimension is
never converted (no density). Starter recipes are bundled read-only data
(``app/data/starter_recipes.json``), not database rows.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_column, updated_at_column, uuid_pk

Servings = Numeric(8, 2)

INGREDIENT_UNITS_SQL = "'each', 'g', 'kg', 'mg', 'oz', 'lb', 'ml', 'l', 'cup', 'tbsp', 'tsp'"


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        CheckConstraint("title = btrim(title) AND title <> ''", name="title_trimmed"),
        CheckConstraint("base_servings > 0", name="base_servings_positive"),
        CheckConstraint(
            "total_minutes IS NULL OR total_minutes BETWEEN 1 AND 10080", name="total_minutes"
        ),
        CheckConstraint("source IN ('manual', 'starter')", name="source"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_recipes_household_title", "household_id", text("lower(title)")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    base_servings: Mapped[Decimal] = mapped_column(Servings, nullable=False)
    # Free text shown next to servings, e.g. "¾ cup" for a sauce or "6 rice balls".
    yield_text: Mapped[str | None] = mapped_column(String(60))
    instructions: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(30)), nullable=False, server_default=text("'{}'")
    )
    # Flavor map data (owner request, D45): a cuisine label and flavor/technique words.
    cuisine: Mapped[str | None] = mapped_column(String(40))
    flavors: Mapped[list[str]] = mapped_column(
        ARRAY(String(30)), nullable=False, server_default=text("'{}'")
    )
    total_minutes: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'manual'"))
    source_ref: Mapped[str | None] = mapped_column(String(80))  # starter slug
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class RecipeIngredient(Base):
    """One line of a recipe. ``product_id`` maps it to stock; free text never deducts.
    ``linked_recipe_id`` points at a recipe that makes it (e.g. a sauce)."""

    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        ForeignKeyConstraint(["household_id", "recipe_id"], ["recipes.household_id", "recipes.id"]),
        ForeignKeyConstraint(
            ["household_id", "product_id"], ["products.household_id", "products.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "linked_recipe_id"], ["recipes.household_id", "recipes.id"]
        ),
        CheckConstraint("label = btrim(label) AND label <> ''", name="label_trimmed"),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="quantity_positive"),
        CheckConstraint("(quantity IS NULL) = (unit IS NULL)", name="quantity_has_unit"),
        CheckConstraint(f"unit IN ({INGREDIENT_UNITS_SQL})", name="unit"),
        CheckConstraint(
            "linked_recipe_id IS NULL OR linked_recipe_id <> recipe_id", name="no_self_link"
        ),
        Index("ix_recipe_ingredients_recipe_order", "recipe_id", "sort_order"),
        Index("ix_recipe_ingredients_household_product", "household_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    linked_recipe_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(String(120))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str | None] = mapped_column(String(8))
    optional: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)


class RecipeCook(Base):
    """A recorded cook. ``snapshot`` keeps requirements, deductions and what was not
    deducted, so history stays accurate after the recipe is edited."""

    __tablename__ = "recipe_cooks"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        ForeignKeyConstraint(["household_id", "recipe_id"], ["recipes.household_id", "recipes.id"]),
        CheckConstraint("servings > 0", name="servings_positive"),
        CheckConstraint("mode IN ('complete', 'partial')", name="mode"),
        Index("ix_recipe_cooks_household_cooked", "household_id", "cooked_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    recipe_version: Mapped[int] = mapped_column(Integer, nullable=False)
    servings: Mapped[Decimal] = mapped_column(Servings, nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    cooked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = created_at_column()
