"""Local authentication, sessions and CSRF (acceptance A18, local portions)."""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.sessions import hash_token
from app.main import create_app
from app.models import AuthSession, User
from tests.conftest import make_settings
from tests.helpers import ORIGIN, PASSWORD, Api, FakeClock, make_account

COOKIE = "kitchen_session"


def replay(api: Api, token: str) -> None:
    """Present exactly this session token (replacing whatever the jar holds)."""
    api.client.cookies.clear()
    api.client.cookies.set(COOKIE, token)


def test_login_sets_hardened_cookie_and_returns_me(api: Api, db: Session) -> None:
    account = make_account(db, email="Owner@Example.test")
    response = api.login("  owner@EXAMPLE.test ")
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["login_email"] == "owner@example.test"
    assert body["memberships"] == [
        {
            "household_id": str(account.household.id),
            "household_name": "Test Household",
            "role": "owner",
        }
    ]
    assert body["csrf_token"]
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    lowered = cookie.lower()
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    assert "path=/" in lowered
    assert "domain=" not in lowered  # host-only
    assert "secure" not in lowered  # test settings use the local-HTTP override


def test_production_cookie_is_secure_host_prefixed(
    engine: object, migrated_database_url: str, db: Session, clock: FakeClock
) -> None:
    make_account(db, email="prod@example.test")
    settings = make_settings(database_url=migrated_database_url, session_cookie_secure=True)
    app = create_app(settings, engine=engine, clock=clock)  # type: ignore[arg-type]
    with TestClient(app, base_url="https://localhost") as client:
        response = Api(client).login("prod@example.test")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("__Host-kitchen_session=")
    assert "secure" in cookie.lower()


def test_only_token_hash_is_stored(api: Api, db: Session) -> None:
    make_account(db, email="hash@example.test")
    api.login("hash@example.test")
    token = api.client.cookies[COOKIE]
    stored = db.scalars(select(AuthSession.token_hash)).all()
    assert stored == [hash_token(token)]
    assert token not in stored


@pytest.mark.parametrize(
    ("email", "password"),
    [("known@example.test", "wrong password here"), ("nobody@example.test", PASSWORD)],
)
def test_login_failure_is_generic(api: Api, db: Session, email: str, password: str) -> None:
    make_account(db, email="known@example.test")
    response = api.login(email, password)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert response.json()["error"]["message"] == "Email or password is incorrect."
    assert "set-cookie" not in response.headers


def test_inactive_user_cannot_log_in(api: Api, db: Session) -> None:
    account = make_account(db, email="inactive@example.test")
    account.user.active = False
    db.commit()
    assert api.login("inactive@example.test").status_code == 401


def test_deactivation_ends_existing_sessions(api: Api, db: Session) -> None:
    account = make_account(db, email="deact@example.test")
    api.login("deact@example.test")
    assert api.get("/auth/me").status_code == 200
    db.get(User, account.user.id).active = False  # type: ignore[union-attr]
    db.commit()
    assert api.get("/auth/me").status_code == 401


def test_login_requires_trusted_origin(client: TestClient, db: Session) -> None:
    make_account(db, email="origin@example.test")
    body = {"email": "origin@example.test", "password": PASSWORD}
    missing = client.post("/api/v1/auth/login", json=body)
    hostile = client.post("/api/v1/auth/login", json=body, headers={"Origin": "https://evil.test"})
    assert missing.status_code == 403
    assert hostile.status_code == 403
    assert "set-cookie" not in hostile.headers


def test_login_rejects_form_encoded_body(client: TestClient, db: Session) -> None:
    """A cross-site HTML form cannot send JSON; form bodies are refused."""
    make_account(db, email="form@example.test")
    response = client.post(
        "/api/v1/auth/login",
        data={"email": "form@example.test", "password": PASSWORD},
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 422


def test_account_rate_limit(api: Api, db: Session, clock: FakeClock) -> None:
    make_account(db, email="limited@example.test")
    for _ in range(5):
        assert api.login("limited@example.test", "wrong password!!").status_code == 401
    blocked = api.login("limited@example.test")  # correct password, still blocked
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert int(blocked.headers["retry-after"]) > 0
    clock.advance(timedelta(minutes=15))
    assert api.login("limited@example.test").status_code == 200


def test_client_rate_limit_spans_accounts(api: Api, db: Session) -> None:
    make_account(db, email="victim@example.test")
    for i in range(20):
        api.login(f"spray-{i}@example.test", "whatever password")
    assert api.login("victim@example.test").status_code == 429


def test_success_resets_account_failures(api: Api, db: Session) -> None:
    make_account(db, email="reset@example.test")
    for _ in range(4):
        api.login("reset@example.test", "wrong password!!")
    assert api.login("reset@example.test").status_code == 200
    for _ in range(4):
        api.login("reset@example.test", "wrong password!!")
    assert api.login("reset@example.test").status_code == 200


def test_me_requires_session(api: Api) -> None:
    response = api.get("/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_logout_revokes_session(api: Api, db: Session) -> None:
    make_account(db, email="logout@example.test")
    api.login("logout@example.test")
    token = api.client.cookies[COOKIE]
    assert api.post("/auth/logout").status_code == 204
    # Replaying the old cookie after logout must fail.
    replay(api, token)
    assert api.get("/auth/me").status_code == 401
    row = db.scalar(select(AuthSession))
    assert row is not None
    assert row.revoked_at is not None


def test_login_rotates_existing_session(api: Api, db: Session) -> None:
    make_account(db, email="rotate@example.test")
    api.login("rotate@example.test")
    first = api.client.cookies[COOKIE]
    api.login("rotate@example.test")
    second = api.client.cookies[COOKIE]
    assert first != second
    revoked = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(first)))
    assert revoked is not None
    assert revoked.revoked_at is not None
    replay(api, first)
    assert api.get("/auth/me").status_code == 401
    replay(api, second)
    assert api.get("/auth/me").status_code == 200


def test_absolute_session_expiry(api: Api, db: Session, clock: FakeClock) -> None:
    make_account(db, email="abs@example.test")
    api.login("abs@example.test")
    for _ in range(4):  # stay active so only the absolute limit applies
        clock.advance(timedelta(days=7))
        assert api.get("/auth/me").status_code == 200
    clock.advance(timedelta(days=2, seconds=1))  # 30 days + 1 s after login
    assert api.get("/auth/me").status_code == 401


def test_idle_session_expiry(api: Api, db: Session, clock: FakeClock) -> None:
    make_account(db, email="idle@example.test")
    api.login("idle@example.test")
    clock.advance(timedelta(days=13))
    assert api.get("/auth/me").status_code == 200  # activity refreshes last_seen_at
    clock.advance(timedelta(days=14))
    assert api.get("/auth/me").status_code == 401


@pytest.mark.parametrize(
    "headers",
    [
        {"X-CSRF-Token": ""},
        {"X-CSRF-Token": "forged-token"},
        {"Origin": "https://evil.test"},
    ],
)
def test_unsafe_requests_require_csrf_and_origin(
    api: Api, db: Session, headers: dict[str, str]
) -> None:
    account = make_account(db, email="csrf@example.test")
    api.login("csrf@example.test")
    response = api.post(
        f"/households/{account.household.id}/locations",
        json={"name": "Fridge", "kind": "fridge"},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    ok = api.post(
        f"/households/{account.household.id}/locations", json={"name": "Fridge", "kind": "fridge"}
    )
    assert ok.status_code == 201


def test_csrf_token_is_bound_to_session(client: TestClient, db: Session) -> None:
    make_account(db, email="a-csrf@example.test")
    b = make_account(db, email="b-csrf@example.test")
    first = Api(client)
    first.login("a-csrf@example.test")
    token_a = first.csrf
    second = Api(client)
    second.login("b-csrf@example.test")  # cookie jar now holds B's session
    second.csrf = token_a  # A's token presented with B's session
    response = second.post(
        f"/households/{b.household.id}/locations", json={"name": "Pantry", "kind": "pantry"}
    )
    assert response.status_code == 403


def test_logout_requires_csrf(api: Api, db: Session) -> None:
    make_account(db, email="lcsrf@example.test")
    api.login("lcsrf@example.test")
    assert api.post("/auth/logout", headers={"X-CSRF-Token": "nope"}).status_code == 403
    assert api.get("/auth/me").status_code == 200


def test_no_credentials_in_logs(api: Api, db: Session, caplog: pytest.LogCaptureFixture) -> None:
    make_account(db, email="secretive@example.test")
    with caplog.at_level(logging.DEBUG):
        api.login("secretive@example.test", "a very wrong password")
        api.login("secretive@example.test")
        api.get("/auth/me")
    token = api.client.cookies[COOKIE]
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    for secret in (PASSWORD, "a very wrong password", "secretive@example.test", token, api.csrf):
        assert secret
        assert secret not in text
