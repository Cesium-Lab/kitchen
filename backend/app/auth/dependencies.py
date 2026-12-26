"""FastAPI dependencies: authentication, CSRF and household scoping (spec §10.1)."""

from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.sessions import cookie_name, csrf_token_for, resolve_session
from app.clock import Clock
from app.config import Settings
from app.db import get_session
from app.errors import ApiError, ErrorCode, not_found
from app.models import AuthSession, Household, HouseholdMember, User

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CSRF_HEADER = "x-csrf-token"

DbSession = Annotated[Session, Depends(get_session)]


def app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def app_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


def require_trusted_origin(request: Request) -> None:
    """Unsafe requests must carry an Origin we serve from. Browsers always send Origin
    on cross-origin and same-origin POST/PUT/PATCH/DELETE fetches."""
    origin = request.headers.get("origin")
    if origin is None or origin not in app_settings(request).trusted_origins():
        raise ApiError(403, ErrorCode.FORBIDDEN, "Request origin is not allowed.")


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession
    csrf_token: str


def current_auth(request: Request, db: DbSession) -> AuthContext:
    settings = app_settings(request)
    token = request.cookies.get(cookie_name(settings))
    resolved = resolve_session(db, token, settings, app_clock(request)()) if token else None
    if resolved is None:
        raise ApiError(401, ErrorCode.NOT_AUTHENTICATED, "Sign in to continue.")
    session_row, user = resolved
    csrf = csrf_token_for(request.app.state.session_secret, session_row.id)
    if request.method in UNSAFE_METHODS:
        require_trusted_origin(request)
        supplied = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(supplied.encode(), csrf.encode()):
            raise ApiError(403, ErrorCode.FORBIDDEN, "CSRF token missing or invalid.")
    return AuthContext(user=user, session=session_row, csrf_token=csrf)


CurrentAuth = Annotated[AuthContext, Depends(current_auth)]


@dataclass(frozen=True)
class HouseholdContext:
    household: Household
    role: str
    auth: AuthContext

    @property
    def household_id(self) -> uuid.UUID:
        return self.household.id


def household_context(
    household_id: uuid.UUID, auth: CurrentAuth, db: DbSession
) -> HouseholdContext:
    """Resolve the path household, requiring membership. Non-members get 404."""
    found = db.execute(
        select(Household, HouseholdMember.role)
        .join(HouseholdMember, HouseholdMember.household_id == Household.id)
        .where(Household.id == household_id, HouseholdMember.user_id == auth.user.id)
    ).one_or_none()
    if found is None:
        raise not_found("Household")
    household, role = found
    return HouseholdContext(household=household, role=role, auth=auth)


HouseholdCtx = Annotated[HouseholdContext, Depends(household_context)]


def require_owner(ctx: HouseholdCtx) -> HouseholdContext:
    if ctx.role != "owner":
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only household owners can do this.")
    return ctx


OwnerCtx = Annotated[HouseholdContext, Depends(require_owner)]
