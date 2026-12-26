"""Capture (Checkpoint 3): barcode lookup cache, scan sessions, food finds; leftover
fields (products.kind, batches.remind_on, batches.recipe_cook_id).

Downgrade drops scan sessions, food finds and the lookup cache, and removes the leftover
columns (reminder dates are lost). Take a backup first.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "product_lookup_cache",
        sa.Column("normalized_barcode", sa.String(length=14), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('found', 'not_found')", name=op.f("ck_product_lookup_cache_status")
        ),
        sa.PrimaryKeyConstraint("normalized_barcode", name=op.f("pk_product_lookup_cache")),
    )
    op.create_table(
        "food_finds",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("location_text", sa.String(length=200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'upcoming'"), nullable=False
        ),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('upcoming', 'attended', 'dismissed')", name=op.f("ck_food_finds_status")
        ),
        sa.CheckConstraint(
            "title = btrim(title) AND title <> ''", name=op.f("ck_food_finds_title_trimmed")
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at", name=op.f("ck_food_finds_ends_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_food_finds_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], name=op.f("fk_food_finds_household_id_households")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_food_finds")),
        sa.UniqueConstraint("household_id", "id", name=op.f("uq_food_finds_household_id_id")),
    )
    op.create_index(
        "ix_food_finds_household_starts", "food_finds", ["household_id", "starts_at"], unique=False
    )
    op.create_table(
        "scan_sessions",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'open'"), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('open', 'committed', 'abandoned')", name=op.f("ck_scan_sessions_status")
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name=op.f("fk_scan_sessions_actor_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_scan_sessions_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_sessions")),
        sa.UniqueConstraint("household_id", "id", name=op.f("uq_scan_sessions_household_id_id")),
    )
    op.create_index(
        "ix_scan_sessions_household_status",
        "scan_sessions",
        ["household_id", "status"],
        unique=False,
    )
    op.create_table(
        "scan_session_items",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("raw_code", sa.String(length=32), nullable=True),
        sa.Column("normalized_barcode", sa.String(length=14), nullable=True),
        sa.Column("product_id", sa.UUID(), nullable=True),
        sa.Column("candidate", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "quantity_mode",
            sa.String(length=16),
            server_default=sa.text("'measured'"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column(
            "quantity_estimated", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("location_id", sa.UUID(), nullable=True),
        sa.Column("count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity_mode IN ('measured', 'unknown')",
            name=op.f("ck_scan_session_items_quantity_mode"),
        ),
        sa.CheckConstraint(
            "count BETWEEN 1 AND 50", name=op.f("ck_scan_session_items_count_range")
        ),
        sa.CheckConstraint(
            "quantity IS NULL OR quantity > 0", name=op.f("ck_scan_session_items_quantity_positive")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "location_id"],
            ["locations.household_id", "locations.id"],
            name=op.f("fk_scan_session_items_household_id_location_id_locations"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "product_id"],
            ["products.household_id", "products.id"],
            name=op.f("fk_scan_session_items_household_id_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "session_id"],
            ["scan_sessions.household_id", "scan_sessions.id"],
            name=op.f("fk_scan_session_items_household_id_session_id_scan_sessions"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_scan_session_items_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_session_items")),
    )
    op.create_index(
        "ix_scan_session_items_session",
        "scan_session_items",
        ["session_id", "sort_order"],
        unique=False,
    )
    op.add_column("inventory_batches", sa.Column("remind_on", sa.Date(), nullable=True))
    op.add_column("inventory_batches", sa.Column("recipe_cook_id", sa.UUID(), nullable=True))
    op.create_index(
        "ix_batches_household_remind_on",
        "inventory_batches",
        ["household_id", "remind_on"],
        unique=False,
        postgresql_where=sa.text("remind_on IS NOT NULL AND status = 'active'"),
    )
    op.add_column(
        "products",
        sa.Column(
            "kind", sa.String(length=16), server_default=sa.text("'ingredient'"), nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_products_kind"), "products", "kind IN ('ingredient', 'leftover')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_products_kind"), "products", type_="check")
    op.drop_column("products", "kind")
    op.drop_index(
        "ix_batches_household_remind_on",
        table_name="inventory_batches",
        postgresql_where=sa.text("remind_on IS NOT NULL AND status = 'active'"),
    )
    op.drop_column("inventory_batches", "recipe_cook_id")
    op.drop_column("inventory_batches", "remind_on")
    op.drop_index("ix_scan_session_items_session", table_name="scan_session_items")
    op.drop_table("scan_session_items")
    op.drop_index("ix_scan_sessions_household_status", table_name="scan_sessions")
    op.drop_table("scan_sessions")
    op.drop_index("ix_food_finds_household_starts", table_name="food_finds")
    op.drop_table("food_finds")
    op.drop_table("product_lookup_cache")
