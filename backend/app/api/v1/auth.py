"""Local sign-in, sign-out and the current-user endpoint (spec §5.1, §10.1)."""

from __future__ import annotations

import logging
from typing import NoReturn

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select

from app.auth.dependencies import (
    AuthContext,
    CurrentAuth,
    DbSession,
    app_clock,
    app_settings,
    require_trusted_origin,
)
from app.auth.passwords import rehash_password, verify_password
from app.auth.sessions import (
    clear_session_cookie,
    cookie_name,
    create_session,
    csrf_token_for,
    hash_token,
    revoke_session,
    set_session_cookie,
)
from app.auth.throttle import LoginThrottle
from app.errors import ApiError, ErrorCode
from app.models import AuthSession, Household, HouseholdMember, User
from app.schemas.auth import LoginRequest, Membership, MeResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("kitchen.auth")

GENERIC_LOGIN_FAILURE = "Email or password is incorrect."


def build_me(db: DbSession, user: User, csrf_token: str) -> MeResponse:
    rows = db.execute(
        select(Household.id, Household.name, HouseholdMember.role)
        .join(HouseholdMember, HouseholdMember.household_id == Household.id)
        .where(HouseholdMember.user_id == user.id)
        .order_by(Household.name, Household.id)
    ).all()
    return MeResponse(
        user=UserOut(id=user.id, display_name=user.display_name, login_email=user.login_email),
        memberships=[
            Membership(household_id=hid, household_name=name, role=role) for hid, name, role in rows
        ],
        csrf_token=csrf_token,
    )


@router.post(
    "/login",
    response_model=MeResponse,
    dependencies=[Depends(require_trusted_origin)],
    responses={401: {"description": "Bad credentials"}, 429: {"description": "Throttled"}},
)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> MeResponse:
    """Login CSRF is prevented by the strict Origin check plus a JSON-only body, which
    a cross-site form cannot send without a CORS preflight (never granted)."""
    settings = app_settings(request)
    now = app_clock(request)()
    throttle: LoginThrottle = request.app.state.login_throttle
    email = body.email.strip().lower()
    client = request.client.host if request.client else "unknown"

    retry_after = throttle.retry_after_seconds(email, client)
    if retry_after is not None:
        logger.warning("login throttled")
        raise_rate_limited(retry_after)

    user = db.scalar(select(User).where(User.login_email == email))
    ok, needs_rehash = verify_password(user.password_hash if user else None, body.password)
    if user is None or not ok or not user.active:
        throttle.record_failure(email, client)
        logger.info("login failed")
        raise ApiError(401, ErrorCode.NOT_AUTHENTICATED, GENERIC_LOGIN_FAILURE)

    throttle.record_success(email)
    if needs_rehash:
        user.password_hash = rehash_password(body.password)

    # Rotate: a session presented with this request is revoked, never reused.
    previous = request.cookies.get(cookie_name(settings))
    if previous:
        old = db.scalar(
            select(AuthSession.id).where(AuthSession.token_hash == hash_token(previous))
        )
        if old is not None:
            revoke_session(db, old, now)

    issued = create_session(db, user, settings, now)
    db.commit()
    set_session_cookie(response, settings, issued.token)
    logger.info("login succeeded")
    return build_me(db, user, csrf_token_for(request.app.state.session_secret, issued.row.id))


def raise_rate_limited(retry_after: int) -> NoReturn:
    raise ApiError(
        429,
        ErrorCode.RATE_LIMITED,
        "Too many sign-in attempts. Try again later.",
        {"retry_after_seconds": retry_after},
        headers={"Retry-After": str(retry_after)},
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: CurrentAuth, request: Request, db: DbSession) -> Response:
    revoke_session(db, auth.session.id, app_clock(request)())
    db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, app_settings(request))
    return response


@router.get("/me", response_model=MeResponse)
def me(auth: CurrentAuth, db: DbSession) -> MeResponse:
    return build_me(db, auth.user, auth.csrf_token)


__all__ = ["AuthContext", "router"]
