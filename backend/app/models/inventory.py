"""Inventory: packages (batches), the append-only stock event ledger, purchase lines and
idempotency records (spec §4.2, §4.3).

Batch balances are materialised current state; every change also writes a stock event
in the same transaction. Only services in ``app.services.inventory`` modify them.
"""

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
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_column, updated_at_column, uuid_pk

Quantity = Numeric(18, 6)
Money = Numeric(14, 2)

BATCH_STATUSES: tuple[str, ...] = ("active", "depleted", "discarded", "closed")
EVENT_TYPES: tuple[str, ...] = (
    "stock_in",
    "consume",
    "waste",
    "correct",
    "move_in",
    "move_out",
    "unknown_close",
)


class InventoryBatch(Base):
    """One package of a product in one location."""

    __tablename__ = "inventory_batches"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        ForeignKeyConstraint(
            ["household_id", "product_id"], ["products.household_id", "products.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "location_id"], ["locations.household_id", "locations.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "origin_batch_id"],
            ["inventory_batches.household_id", "inventory_batches.id"],
        ),
        ForeignKeyConstraint(
            ["household_id", "recipe_cook_id"],
            ["recipe_cooks.household_id", "recipe_cooks.id"],
        ),
        CheckConstraint("quantity_mode IN ('measured', 'unknown')", name="quantity_mode"),
        CheckConstraint("status IN ('active', 'depleted', 'discarded', 'closed')", name="status"),
        # Row-local invariants (spec §4.2): known active > 0, known closed = 0, unknown NULL.
        CheckConstraint(
            "(quantity_mode = 'unknown' AND quantity_remaining IS NULL AND NOT quantity_estimated)"
            " OR (quantity_mode = 'measured' AND status = 'active' AND quantity_remaining > 0)"
            " OR (quantity_mode = 'measured' AND status <> 'active' AND quantity_remaining = 0)",
            name="quantity_matches_mode_and_status",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_batches_household_status_expiry", "household_id", "status", "expires_on"),
        Index("ix_batches_household_product_status", "household_id", "product_id", "status"),
        Index("ix_batches_household_location_status", "household_id", "location_id", "status"),
        Index(
            "ix_batches_household_remind_on",
            "household_id",
            "remind_on",
            postgresql_where=text("remind_on IS NOT NULL AND status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quantity_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity_remaining: Mapped[Decimal | None] = mapped_column(Quantity)
    quantity_estimated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'active'"))
    purchased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_on: Mapped[date | None] = mapped_column(Date)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Provenance: the package this one was split or moved from (None for purchased stock).
    origin_batch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Leftovers: optional in-app reminder date; the recipe cook it came from.
    remind_on: Mapped[date | None] = mapped_column(Date)
    recipe_cook_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class StockEvent(Base):
    """Append-only ledger row. UPDATE and DELETE are rejected by a database trigger."""

    __tablename__ = "stock_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["household_id", "batch_id"], ["inventory_batches.household_id", "inventory_batches.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "product_id"], ["products.household_id", "products.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "recipe_cook_id"],
            ["recipe_cooks.household_id", "recipe_cooks.id"],
        ),
        Index("ix_stock_events_recipe_cook", "recipe_cook_id"),
        CheckConstraint(
            "event_type IN ('stock_in', 'consume', 'waste', 'correct', 'move_in', 'move_out',"
            " 'unknown_close')",
            name="event_type",
        ),
        CheckConstraint("(delta IS NULL) = (unit IS NULL)", name="delta_has_unit"),
        CheckConstraint("event_type <> 'correct' OR reason IS NOT NULL", name="correct_has_reason"),
        Index("ix_stock_events_household_occurred", "household_id", "occurred_at"),
        Index("ix_stock_events_batch_occurred", "batch_id", "occurred_at"),
        Index("ix_stock_events_group", "related_event_group"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    delta: Mapped[Decimal | None] = mapped_column(Quantity)
    unit: Mapped[str | None] = mapped_column(String(8))
    previous_quantity: Mapped[Decimal | None] = mapped_column(Quantity)
    resulting_quantity: Mapped[Decimal | None] = mapped_column(Quantity)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(String(200))
    related_event_group: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    recipe_cook_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = created_at_column()


class PurchaseLine(Base):
    """Recorded purchase of one package (or one untracked item). The only source of
    spending figures."""

    __tablename__ = "purchase_lines"
    __table_args__ = (
        ForeignKeyConstraint(
            ["household_id", "batch_id"], ["inventory_batches.household_id", "inventory_batches.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "receipt_id"],
            ["purchase_receipts.household_id", "purchase_receipts.id"],
        ),
        ForeignKeyConstraint(
            ["household_id", "shopping_item_id"],
            ["shopping_items.household_id", "shopping_items.id"],
        ),
        UniqueConstraint("batch_id"),  # one source line per initially purchased package
        # Stocked lines point at their package; "bought, don't stock" lines carry a label.
        CheckConstraint("batch_id IS NOT NULL OR label IS NOT NULL", name="batch_or_label"),
        CheckConstraint("(recorded_total IS NULL) = (currency IS NULL)", name="total_has_currency"),
        CheckConstraint("recorded_total >= 0", name="total_non_negative"),
        Index("ix_purchase_lines_household_occurred", "household_id", "occurred_at"),
        Index("ix_purchase_lines_receipt", "receipt_id"),
        Index("ix_purchase_lines_shopping_item", "shopping_item_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    receipt_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    shopping_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    label: Mapped[str | None] = mapped_column(String(120))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Quantity)
    unit: Mapped[str | None] = mapped_column(String(8))
    recorded_total: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str | None] = mapped_column(String(3))
    created_at: Mapped[datetime] = created_at_column()


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        PrimaryKeyConstraint("household_id", "actor_user_id", "operation", "key"),
        Index("ix_idempotency_records_created", "created_at"),
    )

    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Written in the same transaction as the claim, so other transactions never see NULL.
    response_status: Mapped[int | None] = mapped_column(Integer)
    response_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
