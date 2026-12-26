"""Idempotency keys for stock mutations (spec §4.3).

The claim, the work and the stored response share one transaction:

1. ``INSERT ... ON CONFLICT DO NOTHING``. If another transaction holds the same key
   uncommitted, PostgreSQL makes us wait until it commits or rolls back.
2. If we inserted, we own the key: do the work, store the response, commit.
3. Otherwise the key is already committed: replay its response when the request hash
   matches, else 409 IDEMPOTENCY_CONFLICT.

A failed operation rolls back its claim too, so the client may retry with the same key.
Records are kept at least ``RETENTION_DAYS`` (``python -m app.cli purge-idempotency``).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models import IdempotencyRecord

RETENTION_DAYS = 30


def request_hash(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class StoredResponse:
    status: int
    body: dict[str, Any]


@dataclass(frozen=True)
class IdempotencyScope:
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    operation: str
    key: uuid.UUID


def claim(
    db: Session, scope: IdempotencyScope, req_hash: str, now: datetime
) -> StoredResponse | None:
    """Return None if this request now owns the key, else the stored response to replay."""
    inserted = db.execute(
        insert(IdempotencyRecord)
        .values(
            household_id=scope.household_id,
            actor_user_id=scope.actor_user_id,
            operation=scope.operation,
            key=scope.key,
            request_hash=req_hash,
            created_at=now,
        )
        .on_conflict_do_nothing()
        .returning(IdempotencyRecord.key)
    ).scalar_one_or_none()
    if inserted is not None:
        return None
    record = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.household_id == scope.household_id,
            IdempotencyRecord.actor_user_id == scope.actor_user_id,
            IdempotencyRecord.operation == scope.operation,
            IdempotencyRecord.key == scope.key,
        )
    )
    if record is None or record.response_status is None or record.response_json is None:
        # Unreachable under the single-transaction contract; fail safe rather than re-run.
        raise ApiError(409, ErrorCode.IDEMPOTENCY_CONFLICT, "Request is still being processed.")
    if record.request_hash != req_hash:
        raise ApiError(
            409,
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "This Idempotency-Key was already used for a different request.",
        )
    return StoredResponse(status=record.response_status, body=record.response_json)


def store(db: Session, scope: IdempotencyScope, status: int, body: dict[str, Any]) -> None:
    record = db.get(
        IdempotencyRecord,
        (scope.household_id, scope.actor_user_id, scope.operation, scope.key),
    )
    if record is None:
        raise RuntimeError("idempotency claim missing")
    record.response_status = status
    record.response_json = body


def purge(db: Session, now: datetime, older_than_days: int = RETENTION_DAYS) -> int:
    if older_than_days < RETENTION_DAYS:
        raise ValueError(f"keys must be kept at least {RETENTION_DAYS} days")
    cutoff = now - timedelta(days=older_than_days)
    result = db.execute(delete(IdempotencyRecord).where(IdempotencyRecord.created_at < cutoff))
    return int(getattr(result, "rowcount", 0) or 0)
