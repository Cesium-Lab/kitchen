"""Baseline: establish the migration chain and require a supported PostgreSQL.

No tables yet; identity, household and catalog tables arrive in 0002 (Checkpoint 1).
Later revisions rely on PostgreSQL 15+ features (e.g. UNIQUE NULLS NOT DISTINCT and
built-in gen_random_uuid()), so fail fast on older servers.

Revision ID: 0001
Revises:
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MIN_SERVER_VERSION_NUM = 150000


def upgrade() -> None:
    version_num = int(op.get_bind().execute(sa.text("SHOW server_version_num")).scalar_one())
    if version_num < MIN_SERVER_VERSION_NUM:
        raise RuntimeError(f"PostgreSQL 15 or newer is required (server_version_num={version_num})")


def downgrade() -> None:
    pass
