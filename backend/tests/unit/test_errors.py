import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from sqlalchemy import create_engine

from app.errors import ApiError, ErrorCode
from app.main import create_app
from tests.conftest import make_settings


class Payload(BaseModel):
    quantity: int = Field(gt=0)


def build_app() -> FastAPI:
    settings = make_settings()
    app = create_app(settings, engine=create_engine(settings.resolved_database_url()))

    @app.get("/api/v1/_test/conflict")
    def conflict() -> None:
        raise ApiError(
            409,
            ErrorCode.STALE_BATCH_VERSION,
            "Inventory changed. Refresh and review before retrying.",
            {"current_version": 3},
        )

    @app.post("/api/v1/_test/validate")
    def validate(payload: Payload) -> Payload:
        return payload

    @app.get("/api/v1/_test/crash")
    def crash() -> None:
        raise RuntimeError("SELECT secret FROM internals")  # must not leak

    return app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(build_app(), raise_server_exceptions=False) as test_client:
        yield test_client


def assert_envelope(body: dict[str, object], code: str, request_id: str) -> dict[str, object]:
    error = body["error"]
    assert isinstance(error, dict)
    assert error["code"] == code
    assert error["request_id"] == request_id
    assert set(error) == {"code", "message", "details", "request_id"}
    return error


def test_api_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/_test/conflict")
    assert response.status_code == 409
    error = assert_envelope(
        response.json(), "STALE_BATCH_VERSION", response.headers["x-request-id"]
    )
    assert error["details"] == {"current_version": 3}


def test_validation_error_does_not_echo_input(client: TestClient) -> None:
    response = client.post("/api/v1/_test/validate", json={"quantity": -12345})
    assert response.status_code == 422
    error = assert_envelope(response.json(), "VALIDATION_ERROR", response.headers["x-request-id"])
    assert "-12345" not in response.text
    details = error["details"]
    assert isinstance(details, dict)
    assert details["fields"][0]["loc"] == ["body", "quantity"]


def test_unknown_route_is_not_found_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert_envelope(response.json(), "NOT_FOUND", response.headers["x-request-id"])


def test_method_not_allowed_envelope(client: TestClient) -> None:
    response = client.delete("/api/v1/health/live")
    assert response.status_code == 405
    assert_envelope(response.json(), "METHOD_NOT_ALLOWED", response.headers["x-request-id"])


def test_unhandled_exception_hides_internals(client: TestClient) -> None:
    response = client.get("/api/v1/_test/crash")
    assert response.status_code == 500
    assert_envelope(response.json(), "INTERNAL_ERROR", response.headers["x-request-id"])
    assert "SELECT" not in response.text
    assert "Traceback" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_safe_incoming_request_id_is_propagated(client: TestClient) -> None:
    request_id = str(uuid.uuid4())
    response = client.get("/api/v1/_test/conflict", headers={"X-Request-ID": request_id})
    assert response.headers["x-request-id"] == request_id
    assert response.json()["error"]["request_id"] == request_id


def test_unsafe_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "<script>x</script>"})
    assert response.headers["x-request-id"] != "<script>x</script>"
    uuid.UUID(response.headers["x-request-id"])


def test_untrusted_host_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"Host": "evil.example"})
    assert response.status_code == 400


def test_security_headers(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_docs_disabled_outside_development(client: TestClient) -> None:
    assert client.get("/api/v1/docs").status_code == 404
