"""Shopping trips (Checkpoint 6): receipt photos per trip, and trips become editable
(``purchase_receipts.updated_at``).

Downgrade drops all receipt photos. Take a backup first.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "purchase_receipt_images",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("receipt_id", sa.UUID(), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "content_type IN ('image/jpeg')", name=op.f("ck_purchase_receipt_images_content_type")
        ),
        sa.CheckConstraint(
            "byte_size > 0 AND byte_size <= 3145728",
            name=op.f("ck_purchase_receipt_images_byte_size_range"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_purchase_receipt_images_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "receipt_id"],
            ["purchase_receipts.household_id", "purchase_receipts.id"],
            name=op.f("fk_purchase_receipt_images_household_id_receipt_id_purchase_receipts"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_purchase_receipt_images_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_receipt_images")),
    )
    op.create_index(
        "ix_purchase_receipt_images_receipt",
        "purchase_receipt_images",
        ["receipt_id", "created_at"],
        unique=False,
    )
    op.add_column(
        "purchase_receipts",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("purchase_receipts", "updated_at")
    op.drop_index("ix_purchase_receipt_images_receipt", table_name="purchase_receipt_images")
    op.drop_table("purchase_receipt_images")
