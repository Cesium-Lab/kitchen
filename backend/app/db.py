"""Database engine, sessions and schema-revision checks."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings

BACKEND_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_ROOT / "migrations"


def build_engine(settings: Settings, database_url: str | None = None) -> Engine:
    return create_engine(
        database_url or settings.resolved_database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={
            "connect_timeout": settings.db_connect_timeout_seconds,
            "application_name": "kitchen-api",
            # Timestamps leave the database in UTC regardless of server configuration.
            "options": "-c timezone=UTC",
        },
    )


def alembic_config(database_url: str | None = None) -> AlembicConfig:
    cfg = AlembicConfig(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    if database_url is not None:
        # Passed via attributes, not the ini, so '%' in passwords needs no escaping.
        cfg.attributes["database_url"] = database_url
    return cfg


@lru_cache(maxsize=1)
def expected_schema_heads() -> frozenset[str]:
    return frozenset(ScriptDirectory.from_config(alembic_config()).get_heads())


def current_schema_revisions(engine: Engine) -> frozenset[str]:
    """Revisions recorded in the database; empty if migrations never ran."""
    with engine.connect() as conn:
        exists = conn.execute(text("SELECT to_regclass('public.alembic_version')")).scalar()
        if exists is None:
            return frozenset()
        rows = conn.execute(text("SELECT version_num FROM alembic_version")).scalars()
        return frozenset(rows)


def get_session(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
