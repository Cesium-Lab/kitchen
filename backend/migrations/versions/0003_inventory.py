"""Inventory (Checkpoint 2): packages, append-only stock events, purchase lines,
idempotency records, and product package size.

stock_events is append-only: a trigger rejects UPDATE and DELETE for every role,
including the owner (TRUNCATE, used only by tests and disaster recovery, is unaffected).
Checkpoint 7 additionally revokes those privileges from the runtime role.

Downgrade drops these tables and ALL inventory history. Take a backup first; never run
it against a database holding real records.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


APPEND_ONLY_FUNCTION = """
CREATE FUNCTION kitchen_reject_modification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
END;
$$
"""


def upgrade() -> None:
    op.create_table(
        "idempotency_records",
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("key", sa.UUID(), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name=op.f("fk_idempotency_records_actor_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_idempotency_records_household_id_households"),
        ),
        sa.PrimaryKeyConstraint(
            "household_id", "actor_user_id", "operation", "key", name=op.f("pk_idempotency_records")
        ),
    )
    op.create_index(
        "ix_idempotency_records_created", "idempotency_records", ["created_at"], unique=False
    )
    op.create_table(
        "inventory_batches",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("location_id", sa.UUID(), nullable=False),
        sa.Column("quantity_mode", sa.String(length=16), nullable=False),
        sa.Column("quantity_remaining", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column(
            "quantity_estimated", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("origin_batch_id", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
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
            "(quantity_mode = 'unknown' AND quantity_remaining IS NULL AND NOT quantity_estimated) OR (quantity_mode = 'measured' AND status = 'active' AND quantity_remaining > 0) OR (quantity_mode = 'measured' AND status <> 'active' AND quantity_remaining = 0)",
            name=op.f("ck_inventory_batches_quantity_matches_mode_and_status"),
        ),
        sa.CheckConstraint(
            "quantity_mode IN ('measured', 'unknown')",
            name=op.f("ck_inventory_batches_quantity_mode"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'depleted', 'discarded', 'closed')",
            name=op.f("ck_inventory_batches_status"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_inventory_batches_version_positive")),
        sa.ForeignKeyConstraint(
            ["household_id", "location_id"],
            ["locations.household_id", "locations.id"],
            name=op.f("fk_inventory_batches_household_id_location_id_locations"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "origin_batch_id"],
            ["inventory_batches.household_id", "inventory_batches.id"],
            name=op.f("fk_inventory_batches_household_id_origin_batch_id_inventory_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "product_id"],
            ["products.household_id", "products.id"],
            name=op.f("fk_inventory_batches_household_id_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_inventory_batches_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_batches")),
        sa.UniqueConstraint(
            "household_id", "id", name=op.f("uq_inventory_batches_household_id_id")
        ),
    )
    op.create_index(
        "ix_batches_household_location_status",
        "inventory_batches",
        ["household_id", "location_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_batches_household_product_status",
        "inventory_batches",
        ["household_id", "product_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_batches_household_status_expiry",
        "inventory_batches",
        ["household_id", "status", "expires_on"],
        unique=False,
    )
    op.create_table(
        "purchase_lines",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("batch_id", sa.UUID(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=8), nullable=True),
        sa.Column("recorded_total", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(recorded_total IS NULL) = (currency IS NULL)",
            name=op.f("ck_purchase_lines_total_has_currency"),
        ),
        sa.CheckConstraint(
            "recorded_total >= 0", name=op.f("ck_purchase_lines_total_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "batch_id"],
            ["inventory_batches.household_id", "inventory_batches.id"],
            name=op.f("fk_purchase_lines_household_id_batch_id_inventory_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_purchase_lines_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_lines")),
        sa.UniqueConstraint("batch_id", name=op.f("uq_purchase_lines_batch_id")),
    )
    op.create_index(
        "ix_purchase_lines_household_occurred",
        "purchase_lines",
        ["household_id", "occurred_at"],
        unique=False,
    )
    op.create_table(
        "stock_events",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("batch_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column("delta", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=8), nullable=True),
        sa.Column("previous_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("resulting_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("related_event_group", sa.UUID(), nullable=True),
        sa.Column("recipe_cook_id", sa.UUID(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type <> 'correct' OR reason IS NOT NULL",
            name=op.f("ck_stock_events_correct_has_reason"),
        ),
        sa.CheckConstraint(
            "event_type IN ('stock_in', 'consume', 'waste', 'correct', 'move_in', 'move_out', 'unknown_close')",
            name=op.f("ck_stock_events_event_type"),
        ),
        sa.CheckConstraint(
            "(delta IS NULL) = (unit IS NULL)", name=op.f("ck_stock_events_delta_has_unit")
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name=op.f("fk_stock_events_actor_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "batch_id"],
            ["inventory_batches.household_id", "inventory_batches.id"],
            name=op.f("fk_stock_events_household_id_batch_id_inventory_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "product_id"],
            ["products.household_id", "products.id"],
            name=op.f("fk_stock_events_household_id_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_stock_events_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_events")),
    )
    op.create_index(
        "ix_stock_events_batch_occurred", "stock_events", ["batch_id", "occurred_at"], unique=False
    )
    op.create_index("ix_stock_events_group", "stock_events", ["related_event_group"], unique=False)
    op.create_index(
        "ix_stock_events_household_occurred",
        "stock_events",
        ["household_id", "occurred_at"],
        unique=False,
    )
    op.add_column(
        "products", sa.Column("package_quantity", sa.Numeric(precision=18, scale=6), nullable=True)
    )
    op.add_column("products", sa.Column("package_label", sa.String(length=40), nullable=True))
    op.create_check_constraint(
        op.f("ck_products_package_quantity_positive"), "products", "package_quantity > 0"
    )
    op.execute(APPEND_ONLY_FUNCTION)
    op.execute(
        "CREATE TRIGGER stock_events_append_only BEFORE UPDATE OR DELETE ON stock_events "
        "FOR EACH ROW EXECUTE FUNCTION kitchen_reject_modification()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS stock_events_append_only ON stock_events")
    op.execute("DROP FUNCTION IF EXISTS kitchen_reject_modification()")
    op.drop_constraint(op.f("ck_products_package_quantity_positive"), "products", type_="check")
    op.drop_column("products", "package_label")
    op.drop_column("products", "package_quantity")
    op.drop_index("ix_stock_events_household_occurred", table_name="stock_events")
    op.drop_index("ix_stock_events_group", table_name="stock_events")
    op.drop_index("ix_stock_events_batch_occurred", table_name="stock_events")
    op.drop_table("stock_events")
    op.drop_index("ix_purchase_lines_household_occurred", table_name="purchase_lines")
    op.drop_table("purchase_lines")
    op.drop_index("ix_batches_household_status_expiry", table_name="inventory_batches")
    op.drop_index("ix_batches_household_product_status", table_name="inventory_batches")
    op.drop_index("ix_batches_household_location_status", table_name="inventory_batches")
    op.drop_table("inventory_batches")
    op.drop_index("ix_idempotency_records_created", table_name="idempotency_records")
    op.drop_table("idempotency_records")
