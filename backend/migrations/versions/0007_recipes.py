"""Recipes (Checkpoint 5): recipes, ingredients (with optional product and linked-recipe
mappings) and cook records; foreign keys from packages and stock events to the cook
they came from.

Downgrade drops recipes and cook history (stock events keep their cook IDs, unlinked).
Take a backup first.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipes",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("base_servings", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("yield_text", sa.String(length=60), nullable=True),
        sa.Column("instructions", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.String(length=30)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("total_minutes", sa.Integer(), nullable=True),
        sa.Column(
            "source", sa.String(length=16), server_default=sa.text("'manual'"), nullable=False
        ),
        sa.Column("source_ref", sa.String(length=80), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
        sa.CheckConstraint("source IN ('manual', 'starter')", name=op.f("ck_recipes_source")),
        sa.CheckConstraint(
            "title = btrim(title) AND title <> ''", name=op.f("ck_recipes_title_trimmed")
        ),
        sa.CheckConstraint("base_servings > 0", name=op.f("ck_recipes_base_servings_positive")),
        sa.CheckConstraint(
            "total_minutes IS NULL OR total_minutes BETWEEN 1 AND 10080",
            name=op.f("ck_recipes_total_minutes"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_recipes_version_positive")),
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], name=op.f("fk_recipes_household_id_households")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipes")),
        sa.UniqueConstraint("household_id", "id", name=op.f("uq_recipes_household_id_id")),
    )
    op.create_index(
        "ix_recipes_household_title",
        "recipes",
        ["household_id", sa.literal_column("lower(title)")],
        unique=False,
    )
    op.create_table(
        "recipe_cooks",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("recipe_id", sa.UUID(), nullable=False),
        sa.Column("recipe_version", sa.Integer(), nullable=False),
        sa.Column("servings", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("cooked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("mode IN ('complete', 'partial')", name=op.f("ck_recipe_cooks_mode")),
        sa.CheckConstraint("servings > 0", name=op.f("ck_recipe_cooks_servings_positive")),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name=op.f("fk_recipe_cooks_actor_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "recipe_id"],
            ["recipes.household_id", "recipes.id"],
            name=op.f("fk_recipe_cooks_household_id_recipe_id_recipes"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_recipe_cooks_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipe_cooks")),
        sa.UniqueConstraint("household_id", "id", name=op.f("uq_recipe_cooks_household_id_id")),
    )
    op.create_index(
        "ix_recipe_cooks_household_cooked",
        "recipe_cooks",
        ["household_id", "cooked_at"],
        unique=False,
    )
    op.create_table(
        "recipe_ingredients",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("recipe_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=True),
        sa.Column("linked_recipe_id", sa.UUID(), nullable=True),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("note", sa.String(length=120), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=8), nullable=True),
        sa.Column("optional", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "label = btrim(label) AND label <> ''", name=op.f("ck_recipe_ingredients_label_trimmed")
        ),
        sa.CheckConstraint(
            "unit IN ('each', 'g', 'kg', 'mg', 'oz', 'lb', 'ml', 'l', 'cup', 'tbsp', 'tsp')",
            name=op.f("ck_recipe_ingredients_unit"),
        ),
        sa.CheckConstraint(
            "(quantity IS NULL) = (unit IS NULL)",
            name=op.f("ck_recipe_ingredients_quantity_has_unit"),
        ),
        sa.CheckConstraint(
            "linked_recipe_id IS NULL OR linked_recipe_id <> recipe_id",
            name=op.f("ck_recipe_ingredients_no_self_link"),
        ),
        sa.CheckConstraint(
            "quantity IS NULL OR quantity > 0", name=op.f("ck_recipe_ingredients_quantity_positive")
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "linked_recipe_id"],
            ["recipes.household_id", "recipes.id"],
            name=op.f("fk_recipe_ingredients_household_id_linked_recipe_id_recipes"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "product_id"],
            ["products.household_id", "products.id"],
            name=op.f("fk_recipe_ingredients_household_id_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "recipe_id"],
            ["recipes.household_id", "recipes.id"],
            name=op.f("fk_recipe_ingredients_household_id_recipe_id_recipes"),
        ),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_recipe_ingredients_household_id_households"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipe_ingredients")),
    )
    op.create_index(
        "ix_recipe_ingredients_household_product",
        "recipe_ingredients",
        ["household_id", "product_id"],
        unique=False,
    )
    op.create_index(
        "ix_recipe_ingredients_recipe_order",
        "recipe_ingredients",
        ["recipe_id", "sort_order"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_inventory_batches_household_id_recipe_cook_id_recipe_cooks"),
        "inventory_batches",
        "recipe_cooks",
        ["household_id", "recipe_cook_id"],
        ["household_id", "id"],
    )
    op.create_index("ix_stock_events_recipe_cook", "stock_events", ["recipe_cook_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_stock_events_household_id_recipe_cook_id_recipe_cooks"),
        "stock_events",
        "recipe_cooks",
        ["household_id", "recipe_cook_id"],
        ["household_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_stock_events_household_id_recipe_cook_id_recipe_cooks"),
        "stock_events",
        type_="foreignkey",
    )
    op.drop_index("ix_stock_events_recipe_cook", table_name="stock_events")
    op.drop_constraint(
        op.f("fk_inventory_batches_household_id_recipe_cook_id_recipe_cooks"),
        "inventory_batches",
        type_="foreignkey",
    )
    op.drop_index("ix_recipe_ingredients_recipe_order", table_name="recipe_ingredients")
    op.drop_index("ix_recipe_ingredients_household_product", table_name="recipe_ingredients")
    op.drop_table("recipe_ingredients")
    op.drop_index("ix_recipe_cooks_household_cooked", table_name="recipe_cooks")
    op.drop_table("recipe_cooks")
    op.drop_index("ix_recipes_household_title", table_name="recipes")
    op.drop_table("recipes")
