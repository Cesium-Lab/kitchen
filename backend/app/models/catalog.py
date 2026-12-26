"""Household-scoped catalog: categories, locations, products (spec §4.2).

Parents expose UNIQUE (household_id, id) so children reference them with composite
foreign keys: a row can never point at another household's category or location.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_column, updated_at_column, uuid_pk

LOCATION_KINDS: tuple[str, ...] = ("fridge", "freezer", "pantry", "counter", "other")
BASE_UNITS: tuple[str, ...] = ("each", "g", "ml")
PRODUCT_SOURCES: tuple[str, ...] = ("manual", "open_food_facts")


def _household_fk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        Index(
            "uq_categories_household_name", "household_id", func.lower(text("name")), unique=True
        ),
        CheckConstraint("name = btrim(name) AND name <> ''", name="name_trimmed"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = _household_fk()
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        Index("uq_locations_household_name", "household_id", func.lower(text("name")), unique=True),
        CheckConstraint("name = btrim(name) AND name <> ''", name="name_trimmed"),
        CheckConstraint("kind IN ('fridge', 'freezer', 'pantry', 'counter', 'other')", name="kind"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = _household_fk()
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        ForeignKeyConstraint(
            ["household_id", "category_id"], ["categories.household_id", "categories.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "default_location_id"], ["locations.household_id", "locations.id"]
        ),
        Index("ix_products_household_name", "household_id", func.lower(text("name"))),
        # Includes archived rows, so restoring never collides (spec §4.2).
        Index(
            "uq_products_household_barcode",
            "household_id",
            "barcode",
            unique=True,
            postgresql_where=text("barcode IS NOT NULL"),
        ),
        CheckConstraint("name = btrim(name) AND name <> ''", name="name_trimmed"),
        CheckConstraint("base_unit IN ('each', 'g', 'ml')", name="base_unit"),
        CheckConstraint("source IN ('manual', 'open_food_facts')", name="source"),
        CheckConstraint("barcode ~ '^[0-9]{14}$'", name="barcode_gtin14"),
        CheckConstraint("package_quantity > 0", name="package_quantity_positive"),
        CheckConstraint("kind IN ('ingredient', 'leftover')", name="kind"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = _household_fk()
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120))
    barcode: Mapped[str | None] = mapped_column(String(14))
    category_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    base_unit: Mapped[str] = mapped_column(String(8), nullable=False)
    default_location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    notes: Mapped[str | None] = mapped_column(Text)
    # User-entered package size in base units (display/prefill only, never inferred).
    package_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    package_label: Mapped[str | None] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'ingredient'")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'manual'"))
    source_ref: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
