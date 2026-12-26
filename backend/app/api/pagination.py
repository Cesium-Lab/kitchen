"""Keyset pagination with opaque cursors (spec §5: default 50, max 100)."""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from typing import Annotated

from fastapi import Query
from sqlalchemy import ColumnElement, SQLColumnExpression, tuple_

from app.errors import ApiError, ErrorCode

DEFAULT_LIMIT = 50
MAX_LIMIT = 100

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Cursor = Annotated[str | None, Query(max_length=512)]


def encode_cursor(sort_value: str, row_id: uuid.UUID) -> str:
    raw = json.dumps([sort_value, str(row_id)], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[str, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        sort_value, row_id = json.loads(base64.urlsafe_b64decode(padded))
        if not isinstance(sort_value, str):
            raise TypeError
        return sort_value, uuid.UUID(str(row_id))
    except (binascii.Error, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid cursor.") from exc


def after_cursor(
    sort_expr: SQLColumnExpression[str], id_expr: SQLColumnExpression[uuid.UUID], cursor: str
) -> ColumnElement[bool]:
    sort_value, row_id = decode_cursor(cursor)
    return tuple_(sort_expr, id_expr) > tuple_(sort_value, row_id)


def encode_offset(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode().rstrip("=")


def decode_offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        offset = json.loads(base64.urlsafe_b64decode(padded))["o"]
        if not isinstance(offset, int) or offset < 0:
            raise TypeError
        return offset
    except (binascii.Error, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid cursor.") from exc
