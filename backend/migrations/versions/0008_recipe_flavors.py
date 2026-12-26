"""Recipe cuisine and flavor words (owner request, 2026-12-26; flavor map data, D45).

Additive: a nullable ``cuisine`` and a ``flavors`` text array (default empty). Downgrade
drops both columns and their values.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("recipes", sa.Column("cuisine", sa.String(length=40), nullable=True))
    op.add_column(
        "recipes",
        sa.Column(
            "flavors",
            postgresql.ARRAY(sa.String(length=30)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("recipes", "flavors")
    op.drop_column("recipes", "cuisine")
