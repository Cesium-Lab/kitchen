"""Liveness and readiness probes. Responses carry no versions, revisions or hostnames."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request, Response
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.db import current_schema_revisions, expected_schema_heads
from app.schemas.health import LiveStatus, ReadyStatus

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger("kitchen.health")


@router.get("/live", response_model=LiveStatus)
def live() -> LiveStatus:
    return LiveStatus(status="ok")


@router.get(
    "/ready",
    response_model=ReadyStatus,
    responses={503: {"model": ReadyStatus, "description": "Database or schema not ready"}},
)
def ready(request: Request, response: Response) -> ReadyStatus:
    engine: Engine = request.app.state.engine
    try:
        revisions = current_schema_revisions(engine)
    except SQLAlchemyError:
        logger.warning("readiness: database unreachable")
        response.status_code = 503
        return ReadyStatus(status="not_ready", database="unreachable", schema_current=False)
    schema_current = revisions == expected_schema_heads()
    if not schema_current:
        logger.warning("readiness: schema revision does not match migration head")
        response.status_code = 503
    return ReadyStatus(
        status="ready" if schema_current else "not_ready",
        database="ok",
        schema_current=schema_current,
    )
