"""Shared fixtures.

Integration tests need ``TEST_DATABASE_URL``: a PostgreSQL DSN for a role allowed to
CREATE DATABASE. Each test session creates uniquely named disposable databases on
that server and drops them afterwards; the database named in the DSN is only used
as the maintenance connection and is never modified.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterator

import pytest
from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import alembic_config, build_engine
from app.main import create_app
from app.models import Base
from tests.helpers import Api, FakeClock

TEST_HOSTS = ["testserver", "localhost"]


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never read the developer's or CI's real configuration variables."""
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "test",
        "database_url": "postgresql+psycopg://unused:unused@127.0.0.1:1/unused",
        "allowed_hosts": TEST_HOSTS,
        "session_cookie_secure": False,
    }
    values.update(overrides)
    return Settings.model_validate(values)


@pytest.fixture(scope="session")
def admin_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail(
            "TEST_DATABASE_URL is not set. Point it at a disposable PostgreSQL server, e.g. "
            "postgresql+psycopg://kitchen@127.0.0.1:55432/postgres (see README 'Testing').",
            pytrace=False,
        )
    return url


@pytest.fixture(scope="session")
def create_database(admin_database_url: str) -> Iterator[Callable[[], str]]:
    """Factory returning DSNs of new empty databases, all dropped at session end."""
    admin = create_engine(admin_database_url, isolation_level="AUTOCOMMIT")
    created: list[str] = []

    def factory() -> str:
        name = f"kitchen_test_{uuid.uuid4().hex[:12]}"
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
        created.append(name)
        return make_url(admin_database_url).set(database=name).render_as_string(hide_password=False)

    yield factory

    with admin.connect() as conn:
        for name in created:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(scope="session")
def migrated_database_url(create_database: Callable[[], str]) -> str:
    url = create_database()
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture(scope="session")
def engine(migrated_database_url: str) -> Iterator[Engine]:
    eng = build_engine(make_settings(database_url=migrated_database_url))
    yield eng
    eng.dispose()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session for arranging and inspecting data. Tables are emptied after each test."""
    with Session(engine, expire_on_commit=False) as session:
        yield session
    with engine.begin() as conn:
        tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        if tables:
            conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def app(engine: Engine, migrated_database_url: str, clock: FakeClock, db: Session) -> FastAPI:
    # Depends on `db` so every test using the app gets the post-test table cleanup.
    return create_app(make_settings(database_url=migrated_database_url), engine=engine, clock=clock)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


@pytest.fixture
def api(client: TestClient) -> Api:
    return Api(client)
