"""Test helpers: fake clock, account factories and an authenticated API client."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy.orm import Session

from app.models import Household, User
from app.services.households import add_member, create_household, create_local_user

ORIGIN = "http://localhost:8080"
PASSWORD = "correct horse battery staple"  # synthetic test credential


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 12, 26, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


@dataclass
class Account:
    user: User
    household: Household
    email: str


def make_account(
    db: Session,
    email: str | None = None,
    role: str = "owner",
    household: Household | None = None,
    password: str = PASSWORD,
) -> Account:
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.test"
    user = create_local_user(db, email, "Test User", password)
    if household is None:
        household = create_household(db, "Test Household", "America/Los_Angeles")
    add_member(db, household, user, role)
    db.commit()
    return Account(user=user, household=household, email=email)


class Api:
    """Wraps TestClient: sends Origin and the CSRF token like the web app does."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.csrf: str | None = None

    def login(self, email: str, password: str = PASSWORD) -> Response:
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            headers={"Origin": ORIGIN},
        )
        if response.status_code == 200:
            self.csrf = response.json()["csrf_token"]
        return response

    def _headers(self, extra: dict[str, str] | None) -> dict[str, str]:
        headers = {"Origin": ORIGIN}
        if self.csrf:
            headers["X-CSRF-Token"] = self.csrf
        headers.update(extra or {})
        return headers

    def get(self, path: str, **params: Any) -> Response:
        return self.client.get(f"/api/v1{path}", params=params or None)

    def post(self, path: str, json: Any = None, headers: dict[str, str] | None = None) -> Response:
        return self.client.post(f"/api/v1{path}", json=json, headers=self._headers(headers))

    def patch(self, path: str, json: Any = None, headers: dict[str, str] | None = None) -> Response:
        return self.client.patch(f"/api/v1{path}", json=json, headers=self._headers(headers))

    def put(self, path: str, json: Any = None, headers: dict[str, str] | None = None) -> Response:
        return self.client.put(f"/api/v1{path}", json=json, headers=self._headers(headers))

    def delete(self, path: str, headers: dict[str, str] | None = None) -> Response:
        return self.client.delete(f"/api/v1{path}", headers=self._headers(headers))
