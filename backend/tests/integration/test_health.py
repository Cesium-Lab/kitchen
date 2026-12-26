from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.main import create_app
from tests.conftest import make_settings


def test_live(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"


def test_ready_on_migrated_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok", "schema_current": True}


def test_ready_reports_unmigrated_schema(create_database: Callable[[], str]) -> None:
    url = create_database()
    engine = create_engine(url)
    try:
        app = create_app(make_settings(database_url=url), engine=engine)
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
        assert response.status_code == 503
        assert response.json() == {
            "status": "not_ready",
            "database": "ok",
            "schema_current": False,
        }
    finally:
        engine.dispose()


def test_ready_reports_unreachable_database() -> None:
    # Port 1 on loopback: connection refused immediately, no network access.
    url = "postgresql+psycopg://nobody:secret-pw@127.0.0.1:1/none"
    engine = create_engine(url, connect_args={"connect_timeout": 1})
    try:
        app = create_app(make_settings(database_url=url), engine=engine)
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
        assert response.status_code == 503
        body = response.text
        assert response.json()["database"] == "unreachable"
        assert "secret-pw" not in body
        assert "127.0.0.1" not in body
    finally:
        engine.dispose()


def test_database_sessions_use_utc(engine: object) -> None:
    from sqlalchemy import text

    with engine.connect() as conn:  # type: ignore[attr-defined]
        assert conn.execute(text("SHOW timezone")).scalar() == "UTC"
