"""Shopping (Checkpoint 4): low-stock thresholds, shopping lists and items, purchase
receipts (spec §4.2, §7.1).

Quantities on thresholds and items are stored in the product's base unit
(``each``/``g``/``ml``). ``display_unit`` remembers how the user entered the amount
(``package`` or an input unit such as ``lb``) so it can be shown back the same way.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_column, updated_at_column, uuid_pk

Quantity = Numeric(18, 6)

DISPLAY_UNITS_SQL = (
    "'package', 'each', 'g', 'kg', 'mg', 'oz', 'lb', 'ml', 'l', 'cup', 'tbsp', 'tsp'"
)


class StockThreshold(Base):
    """'Keep at least' amount for one product. None by default (spec §7.1)."""

    __tablename__ = "stock_thresholds"
    __table_args__ = (
        UniqueConstraint("household_id", "product_id"),
        ForeignKeyConstraint(
            ["household_id", "product_id"], ["products.household_id", "products.id"]
        ),
        CheckConstraint("min_quantity > 0", name="min_quantity_positive"),
        CheckConstraint(f"display_unit IN ({DISPLAY_UNITS_SQL})", name="display_unit"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    min_quantity: Mapped[Decimal] = mapped_column(Quantity, nullable=False)
    display_unit: Mapped[str] = mapped_column(String(8), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ShoppingList(Base):
    __tablename__ = "shopping_lists"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        CheckConstraint("status IN ('active', 'archived')", name="status"),
        CheckConstraint("name = btrim(name) AND name <> ''", name="name_trimmed"),
        Index("ix_shopping_lists_household_status", "household_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'active'"))
    # NULL for the list created automatically with the household.
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ShoppingItem(Base):
    """One line on a list: free text, or linked to a product.

    Checking an item never changes stock; only checkout does (spec §3.4). Purchased
    progress is capped at the target. Items with purchase history are never deleted:
    removing them sets status ``removed``.
    """

    __tablename__ = "shopping_items"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        ForeignKeyConstraint(
            ["household_id", "list_id"], ["shopping_lists.household_id", "shopping_lists.id"]
        ),
        ForeignKeyConstraint(
            ["household_id", "product_id"], ["products.household_id", "products.id"]
        ),
        CheckConstraint("status IN ('open', 'checked', 'purchased', 'removed')", name="status"),
        CheckConstraint("label = btrim(label) AND label <> ''", name="label_trimmed"),
        CheckConstraint(
            "(target_quantity IS NULL AND unit IS NULL AND display_unit IS NULL)"
            " OR (target_quantity > 0 AND unit IN ('each', 'g', 'ml')"
            f" AND display_unit IN ({DISPLAY_UNITS_SQL}))",
            name="target_has_units",
        ),
        CheckConstraint(
            "purchased_quantity IS NULL OR (purchased_quantity > 0 AND target_quantity IS NOT NULL"
            " AND purchased_quantity <= target_quantity)",
            name="purchased_within_target",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_shopping_items_household_list_status", "household_id", "list_id", "status"),
        Index("ix_shopping_items_household_product", "household_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    list_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    target_quantity: Mapped[Decimal | None] = mapped_column(Quantity)
    unit: Mapped[str | None] = mapped_column(String(8))
    display_unit: Mapped[str | None] = mapped_column(String(8))
    purchased_quantity: Mapped[Decimal | None] = mapped_column(Quantity)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'open'"))
    notes: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    purchased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class PurchaseReceipt(Base):
    """Groups the purchase lines of one checkout (a shopping trip). Not OCR."""

    __tablename__ = "purchase_receipts"
    __table_args__ = (
        UniqueConstraint("household_id", "id"),
        Index("ix_purchase_receipts_household_occurred", "household_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    merchant: Mapped[str | None] = mapped_column(String(120))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class PurchaseReceiptImage(Base):
    """A receipt photo on a shopping trip. Stored re-encoded (metadata such as GPS
    stripped). Household members only (receipts can show card digits and spending)."""

    __tablename__ = "purchase_receipt_images"
    __table_args__ = (
        ForeignKeyConstraint(
            ["household_id", "receipt_id"],
            ["purchase_receipts.household_id", "purchase_receipts.id"],
        ),
        CheckConstraint("content_type IN ('image/jpeg')", name="content_type"),
        CheckConstraint("byte_size > 0 AND byte_size <= 3145728", name="byte_size_range"),
        Index("ix_purchase_receipt_images_receipt", "receipt_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id"), nullable=False
    )
    receipt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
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
