"""Opaque server-side sessions and session-bound CSRF tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AuthSession, User

TOKEN_BYTES = 32
# Avoid a database write on every request: refresh last_seen_at at most this often.
LAST_SEEN_RESOLUTION = timedelta(minutes=5)


def cookie_name(settings: Settings) -> str:
    # __Host- prefix: browser enforces Secure, Path=/ and no Domain (host-only).
    return "__Host-kitchen_session" if settings.session_cookie_secure else "kitchen_session"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token_for(secret: bytes, session_id: uuid.UUID) -> str:
    digest = hmac.new(secret, b"csrf:" + session_id.bytes, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


@dataclass(frozen=True)
class IssuedSession:
    row: AuthSession
    token: str


def create_session(db: Session, user: User, settings: Settings, now: datetime) -> IssuedSession:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    row = AuthSession(
        user_id=user.id,
        token_hash=hash_token(token),
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=settings.session_absolute_days),
    )
    db.add(row)
    db.flush()
    return IssuedSession(row=row, token=token)


def resolve_session(
    db: Session, token: str, settings: Settings, now: datetime
) -> tuple[AuthSession, User] | None:
    """Return the live session and its active user, or None if invalid/expired/revoked."""
    found = db.execute(
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(AuthSession.token_hash == hash_token(token))
    ).one_or_none()
    if found is None:
        return None
    session_row, user = found
    idle_limit = session_row.last_seen_at + timedelta(days=settings.session_idle_days)
    if (
        session_row.revoked_at is not None
        or session_row.expires_at <= now
        or idle_limit <= now
        or not user.active
    ):
        return None
    if now - session_row.last_seen_at >= LAST_SEEN_RESOLUTION:
        session_row.last_seen_at = now
        db.commit()
    return session_row, user


def revoke_session(db: Session, session_id: uuid.UUID, now: datetime) -> None:
    db.execute(
        update(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key=cookie_name(settings),
        value=token,
        max_age=settings.session_absolute_days * 86400,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=cookie_name(settings),
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
