"""Food find images (owner request, 2026-12-26).

Photos are stored re-encoded as JPEG (metadata such as GPS stripped, at most 1600 px).
Downgrade drops the table and all photos. Take a backup first.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "food_find_images",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("food_find_id", sa.UUID(), nullable=False),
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
            "content_type IN ('image/jpeg')", name=op.f("ck_food_find_images_content_type")
        ),
        sa.CheckConstraint(
            "byte_size > 0 AND byte_size <= 3145728",
            name=op.f("ck_food_find_images_byte_size_range"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_food_find_images_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "food_find_id"],
            ["food_finds.household_id", "food_finds.id"],
            name=op.f("fk_food_find_images_household_id_food_find_id_food_finds"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_food_find_images_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_food_find_images")),
    )
    op.create_index(
        "ix_food_find_images_find", "food_find_images", ["food_find_id", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_food_find_images_find", table_name="food_find_images")
    op.drop_table("food_find_images")
