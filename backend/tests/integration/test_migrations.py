from collections.abc import Callable

from alembic import command
from sqlalchemy import create_engine

from app.db import alembic_config, current_schema_revisions, expected_schema_heads


def test_single_migration_head() -> None:
    assert len(expected_schema_heads()) == 1


def test_fresh_database_upgrades_to_head(create_database: Callable[[], str]) -> None:
    url = create_database()
    engine = create_engine(url)
    try:
        assert current_schema_revisions(engine) == frozenset()
        command.upgrade(alembic_config(url), "head")
        assert current_schema_revisions(engine) == expected_schema_heads()
    finally:
        engine.dispose()


def test_every_revision_upgrades_stepwise_and_round_trips(
    create_database: Callable[[], str],
) -> None:
    """Upgrade one revision at a time from empty (the path an existing deployment
    takes), then downgrade to base and upgrade again on the same database."""
    url = create_database()
    cfg = alembic_config(url)
    engine = create_engine(url)
    try:
        heads = expected_schema_heads()
        for _ in range(100):
            if current_schema_revisions(engine) == heads:
                break
            command.upgrade(cfg, "+1")
        assert current_schema_revisions(engine) == heads
        command.downgrade(cfg, "base")
        assert current_schema_revisions(engine) == frozenset()
        command.upgrade(cfg, "head")
        assert current_schema_revisions(engine) == heads
    finally:
        engine.dispose()


def test_models_match_migrations(migrated_database_url: str) -> None:
    """Fails if ORM models changed without a corresponding migration."""
    command.check(alembic_config(migrated_database_url))
