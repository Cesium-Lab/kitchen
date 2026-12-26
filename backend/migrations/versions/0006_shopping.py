"""Shopping (Checkpoint 4): low-stock thresholds, shopping lists and items, purchase
receipts; purchase lines gain receipt / shopping item links and untracked ("bought,
don't stock") lines. Every existing household gets one active default list.

Downgrade drops thresholds, lists, items and receipts, and deletes untracked purchase
lines (they have no package). Take a backup first.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "purchase_receipts",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("merchant", sa.String(length=120), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name=op.f("fk_purchase_receipts_actor_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_purchase_receipts_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_receipts")),
        sa.UniqueConstraint(
            "household_id", "id", name=op.f("uq_purchase_receipts_household_id_id")
        ),
    )
    op.create_index(
        "ix_purchase_receipts_household_occurred",
        "purchase_receipts",
        ["household_id", "occurred_at"],
        unique=False,
    )
    op.create_table(
        "shopping_lists",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column("created_by", sa.UUID(), nullable=True),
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
            "name = btrim(name) AND name <> ''", name=op.f("ck_shopping_lists_name_trimmed")
        ),
        sa.CheckConstraint(
            "status IN ('active', 'archived')", name=op.f("ck_shopping_lists_status")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_shopping_lists_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_shopping_lists_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shopping_lists")),
        sa.UniqueConstraint("household_id", "id", name=op.f("uq_shopping_lists_household_id_id")),
    )
    op.create_index(
        "ix_shopping_lists_household_status",
        "shopping_lists",
        ["household_id", "status"],
        unique=False,
    )
    op.create_table(
        "shopping_items",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("list_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=True),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("target_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=8), nullable=True),
        sa.Column("display_unit", sa.String(length=8), nullable=True),
        sa.Column("purchased_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'open'"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=True),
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
            "(target_quantity IS NULL AND unit IS NULL AND display_unit IS NULL) OR (target_quantity > 0 AND unit IN ('each', 'g', 'ml') AND display_unit IN ('package', 'each', 'g', 'kg', 'mg', 'oz', 'lb', 'ml', 'l', 'cup', 'tbsp', 'tsp'))",
            name=op.f("ck_shopping_items_target_has_units"),
        ),
        sa.CheckConstraint(
            "label = btrim(label) AND label <> ''", name=op.f("ck_shopping_items_label_trimmed")
        ),
        sa.CheckConstraint(
            "status IN ('open', 'checked', 'purchased', 'removed')",
            name=op.f("ck_shopping_items_status"),
        ),
        sa.CheckConstraint(
            "purchased_quantity IS NULL OR (purchased_quantity > 0 AND target_quantity IS NOT NULL AND purchased_quantity <= target_quantity)",
            name=op.f("ck_shopping_items_purchased_within_target"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_shopping_items_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_shopping_items_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "list_id"],
            ["shopping_lists.household_id", "shopping_lists.id"],
            name=op.f("fk_shopping_items_household_id_list_id_shopping_lists"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "product_id"],
            ["products.household_id", "products.id"],
            name=op.f("fk_shopping_items_household_id_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_shopping_items_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shopping_items")),
        sa.UniqueConstraint("household_id", "id", name=op.f("uq_shopping_items_household_id_id")),
    )
    op.create_index(
        "ix_shopping_items_household_list_status",
        "shopping_items",
        ["household_id", "list_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_shopping_items_household_product",
        "shopping_items",
        ["household_id", "product_id"],
        unique=False,
    )
    op.create_table(
        "stock_thresholds",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("min_quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("display_unit", sa.String(length=8), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
            "display_unit IN ('package', 'each', 'g', 'kg', 'mg', 'oz', 'lb', 'ml', 'l', 'cup', 'tbsp', 'tsp')",
            name=op.f("ck_stock_thresholds_display_unit"),
        ),
        sa.CheckConstraint(
            "min_quantity > 0", name=op.f("ck_stock_thresholds_min_quantity_positive")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "product_id"],
            ["products.household_id", "products.id"],
            name=op.f("fk_stock_thresholds_household_id_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_stock_thresholds_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_thresholds")),
        sa.UniqueConstraint(
            "household_id", "product_id", name=op.f("uq_stock_thresholds_household_id_product_id")
        ),
    )
    op.add_column("purchase_lines", sa.Column("receipt_id", sa.UUID(), nullable=True))
    op.add_column("purchase_lines", sa.Column("shopping_item_id", sa.UUID(), nullable=True))
    op.add_column("purchase_lines", sa.Column("label", sa.String(length=120), nullable=True))
    op.alter_column("purchase_lines", "batch_id", existing_type=sa.UUID(), nullable=True)
    op.create_index("ix_purchase_lines_receipt", "purchase_lines", ["receipt_id"], unique=False)
    op.create_index(
        "ix_purchase_lines_shopping_item", "purchase_lines", ["shopping_item_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_purchase_lines_household_id_receipt_id_purchase_receipts"),
        "purchase_lines",
        "purchase_receipts",
        ["household_id", "receipt_id"],
        ["household_id", "id"],
    )
    op.create_foreign_key(
        op.f("fk_purchase_lines_household_id_shopping_item_id_shopping_items"),
        "purchase_lines",
        "shopping_items",
        ["household_id", "shopping_item_id"],
        ["household_id", "id"],
    )
    op.create_check_constraint(
        op.f("ck_purchase_lines_batch_or_label"),
        "purchase_lines",
        "batch_id IS NOT NULL OR label IS NOT NULL",
    )
    # One active default list per existing household (new households get one at creation).
    op.execute(
        "INSERT INTO shopping_lists (household_id, name) SELECT id, 'Shopping list' FROM households"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_purchase_lines_batch_or_label"), "purchase_lines", type_="check")
    op.execute("DELETE FROM purchase_lines WHERE batch_id IS NULL")
    op.drop_constraint(
        op.f("fk_purchase_lines_household_id_shopping_item_id_shopping_items"),
        "purchase_lines",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_purchase_lines_household_id_receipt_id_purchase_receipts"),
        "purchase_lines",
        type_="foreignkey",
    )
    op.drop_index("ix_purchase_lines_shopping_item", table_name="purchase_lines")
    op.drop_index("ix_purchase_lines_receipt", table_name="purchase_lines")
    op.alter_column("purchase_lines", "batch_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("purchase_lines", "label")
    op.drop_column("purchase_lines", "shopping_item_id")
    op.drop_column("purchase_lines", "receipt_id")
    op.drop_table("stock_thresholds")
    op.drop_index("ix_shopping_items_household_product", table_name="shopping_items")
    op.drop_index("ix_shopping_items_household_list_status", table_name="shopping_items")
    op.drop_table("shopping_items")
    op.drop_index("ix_shopping_lists_household_status", table_name="shopping_lists")
    op.drop_table("shopping_lists")
    op.drop_index("ix_purchase_receipts_household_occurred", table_name="purchase_receipts")
    op.drop_table("purchase_receipts")
