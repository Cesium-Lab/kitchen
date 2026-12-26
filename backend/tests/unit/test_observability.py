import json
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.main import create_app
from app.observability import JsonFormatter
from tests.conftest import make_settings


def test_json_formatter_emits_whitelisted_extras_only() -> None:
    record = logging.LogRecord("kitchen.access", logging.INFO, __file__, 1, "request", None, None)
    record.__dict__.update({"route": "/api/v1/x", "status": 200, "password": "hunter2"})
    payload = json.loads(JsonFormatter().format(record))
    assert payload["route"] == "/api/v1/x"
    assert payload["status"] == 200
    assert "password" not in payload
    assert "hunter2" not in json.dumps(payload)


def test_access_log_uses_route_template_not_raw_path(caplog: pytest.LogCaptureFixture) -> None:
    settings = make_settings()
    app = create_app(settings, engine=create_engine(settings.resolved_database_url()))

    @app.get("/api/v1/_test/items/{barcode}")
    def item(barcode: str) -> dict[str, str]:
        return {"ok": "yes"}

    with caplog.at_level(logging.INFO, logger="kitchen.access"), TestClient(app) as client:
        client.get("/api/v1/_test/items/0123456789012?note=private")
    records = [r for r in caplog.records if r.name == "kitchen.access"]
    assert records, "expected an access log record"
    record = records[-1]
    assert record.__dict__["route"] == "/api/v1/_test/items/{barcode}"
    assert record.__dict__["status"] == 200
    assert "0123456789012" not in JsonFormatter().format(record)
    assert "private" not in JsonFormatter().format(record)


@pytest.mark.parametrize(
    ("path", "expected"),
    [("/api/v1/health/live", "/api/v1/health/live"), ("/api/v1/nope/123", "unmatched")],
)
def test_access_log_route_for_nested_and_unmatched_routes(
    caplog: pytest.LogCaptureFixture, path: str, expected: str
) -> None:
    settings = make_settings()
    app = create_app(settings, engine=create_engine(settings.resolved_database_url()))
    with caplog.at_level(logging.INFO, logger="kitchen.access"), TestClient(app) as client:
        client.get(path)
    records = [r for r in caplog.records if r.name == "kitchen.access"]
    assert records[-1].__dict__["route"] == expected
