"""Route-level wrapper running a stock mutation under an Idempotency-Key (spec §4.3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Annotated, Any

from fastapi import Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import HouseholdContext
from app.services.idempotency import IdempotencyScope, claim, request_hash, store

IdempotencyKey = Annotated[
    uuid.UUID,
    Header(
        alias="Idempotency-Key",
        description="Client-generated UUID. Retry an uncertain request with the same key.",
    ),
]
REPLAY_HEADER = "Idempotent-Replayed"


def run_idempotent(
    db: Session,
    ctx: HouseholdContext,
    operation: str,
    key: uuid.UUID,
    payload: Mapping[str, Any],
    action: Callable[[], tuple[int, BaseModel]],
    now: datetime,
) -> JSONResponse:
    """Claim the key, run the action, store and commit; or replay a committed response."""
    scope = IdempotencyScope(ctx.household_id, ctx.auth.user.id, operation, key)
    try:
        stored = claim(db, scope, request_hash(payload), now)
        if stored is not None:
            db.rollback()
            return JSONResponse(
                stored.body, status_code=stored.status, headers={REPLAY_HEADER: "true"}
            )
        status, model = action()
        body = model.model_dump(mode="json")
        store(db, scope, status, body)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return JSONResponse(body, status_code=status)
