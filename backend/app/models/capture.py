"""Scanning sessions, barcode lookup cache and campus food finds (Checkpoint 3)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_column, updated_at_column, uuid_pk


class ProductLookupCache(Base):
    """Public product metadata from an external provider, keyed by GTIN-14.
    Never contains household data."""

    __tablename__ = "product_lookup_cache"
    __table_args__ = (CheckConstraint("status IN ('found', 'not_found')", name="status"),)

    normalized_barcode: Mapped[str] = mapped_column(String(14), primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ScanSession(Base):
    """A batch of scanned items reviewed together before anything is stocked."""

    __tablename__ = "scan_sessions"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        CheckConstraint("status IN ('open', 'committed', 'abandoned')", name="status"),
        Index("ix_scan_sessions_household_status", "household_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'open'"))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ScanSessionItem(Base):
    __tablename__ = "scan_session_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["household_id", "session_id"], ["scan_sessions.household_id", "scan_sessions.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "product_id"], ["products.household_id", "products.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "location_id"], ["locations.household_id", "locations.id"]
        ),
        CheckConstraint("quantity_mode IN ('measured', 'unknown')", name="quantity_mode"),
        CheckConstraint("count BETWEEN 1 AND 50", name="count_range"),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="quantity_positive"),
        Index("ix_scan_session_items_session", "session_id", "sort_order"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    raw_code: Mapped[str | None] = mapped_column(String(32))
    normalized_barcode: Mapped[str | None] = mapped_column(String(14))
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    candidate: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    quantity_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'measured'")
    )
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))  # per package, base unit
    quantity_estimated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    expires_on: Mapped[date | None] = mapped_column(Date)
    location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class FoodFind(Base):
    """A campus free-food opportunity. Not inventory: never creates stock."""

    __tablename__ = "food_finds"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        CheckConstraint("status IN ('upcoming', 'attended', 'dismissed')", name="status"),
        CheckConstraint("ends_at IS NULL OR ends_at >= starts_at", name="ends_after_start"),
        CheckConstraint("title = btrim(title) AND title <> ''", name="title_trimmed"),
        Index("ix_food_finds_household_starts", "household_id", "starts_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    location_text: Mapped[str] = mapped_column(String(200), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'upcoming'")
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class FoodFindImage(Base):
    """A photo attached to a food find. Stored re-encoded (metadata such as GPS stripped).
    Viewable by any signed-in user by ID (owner decision D37); managed by the household."""

    __tablename__ = "food_find_images"
    __table_args__ = (
        ForeignKeyConstraint(
            ["household_id", "food_find_id"], ["food_finds.household_id", "food_finds.id"]
        ),
        CheckConstraint("content_type IN ('image/jpeg')", name="content_type"),
        CheckConstraint("byte_size > 0 AND byte_size <= 3145728", name="byte_size_range"),
        Index("ix_food_find_images_find", "food_find_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    food_find_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = created_at_column()
