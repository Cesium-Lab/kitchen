"""Inventory routes: combined rows, packages (batches), stock mutations, history."""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from collections.abc import Callable, Mapping
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.api.idempotent import IdempotencyKey, run_idempotent
from app.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_offset, encode_offset
from app.auth.dependencies import DbSession, HouseholdContext, HouseholdCtx, app_clock
from app.errors import ApiError, ErrorCode, not_found
from app.models import InventoryBatch, Product
from app.schemas.inventory import (
    BatchActionResponse,
    BatchOut,
    BatchPage,
    BatchUpdate,
    CorrectRequest,
    EventPage,
    InventoryPage,
    MoveRequest,
    MoveResponse,
    RemoveRequest,
    StockInRequest,
    StockInResponse,
)
from app.services import inventory
from app.services.expiry import ExpiryBucket, household_today
from app.services.inventory_view import batch_out, inventory_rows, list_events

router = APIRouter(prefix="/households/{household_id}", tags=["inventory"])

# expiry: use soonest first; name / name_desc; recent: newest package first;
# packages: most packages first.
InventorySort = Literal["expiry", "name", "name_desc", "recent", "packages"]

EventType = Literal[
    "stock_in", "consume", "waste", "correct", "move_in", "move_out", "unknown_close"
]


class _View:
    """Per-request helpers: household 'today' and batch serialisation."""

    def __init__(self, ctx: HouseholdContext, request: Request, db: DbSession) -> None:
        self.ctx = ctx
        self.db = db
        self.now: datetime = app_clock(request)()
        self.today: date = household_today(self.now, ctx.household.timezone)
        self.actor = inventory.Actor(ctx.household, ctx.auth.user.id, self.now)

    def unit_of(self, product_id: uuid.UUID) -> str:
        unit = self.db.scalar(
            select(Product.base_unit).where(
                Product.household_id == self.ctx.household_id, Product.id == product_id
            )
        )
        if unit is None:
            raise not_found("Product")
        return unit

    def out(self, batch: InventoryBatch) -> BatchOut:
        return batch_out(
            batch,
            self.unit_of(batch.product_id),
            self.today,
            self.ctx.household.expiry_warning_days,
        )

    def mutate(
        self,
        operation: str,
        key: uuid.UUID,
        payload: Mapping[str, object],
        action: Callable[[], tuple[int, BaseModel]],
    ) -> JSONResponse:
        return run_idempotent(self.db, self.ctx, operation, key, payload, action, self.now)


# ---- reads ---------------------------------------------------------------------------


@router.get("/inventory", response_model=InventoryPage)
def get_inventory(
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    search: Annotated[str | None, Query(max_length=120)] = None,
    category_id: Annotated[
        list[uuid.UUID] | None, Query(description="Repeatable (any of).")
    ] = None,
    location_id: Annotated[
        list[uuid.UUID] | None, Query(description="Repeatable (any of).")
    ] = None,
    expiry: Annotated[list[ExpiryBucket] | None, Query(description="Repeatable (any of).")] = None,
    sort: InventorySort = "expiry",
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> InventoryPage:
    """One row per in-stock product with its packages (spec §3.3). Offset-paged."""
    view = _View(ctx, request, db)
    rows = inventory_rows(
        db,
        ctx.household,
        view.today,
        search=search,
        category_id=category_id,
        location_id=location_id,
        expiry=expiry,
        sort=sort,
    )
    offset = decode_offset(cursor)
    page = rows[offset : offset + limit]
    more = offset + limit < len(rows)
    return InventoryPage(
        items=page, next_cursor=encode_offset(offset + limit) if more else None, today=view.today
    )


@router.get("/batches", response_model=BatchPage)
def list_batches(
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    product_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    include_closed: bool = False,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> BatchPage:
    """Packages in FEFO order (earliest known expiry first)."""
    view = _View(ctx, request, db)
    stmt = select(InventoryBatch).where(InventoryBatch.household_id == ctx.household_id)
    if product_id is not None:
        stmt = stmt.where(InventoryBatch.product_id == product_id)
    if location_id is not None:
        stmt = stmt.where(InventoryBatch.location_id == location_id)
    if not include_closed:
        stmt = stmt.where(InventoryBatch.status == "active")
    batches = sorted(db.scalars(stmt).all(), key=inventory.fefo_key)
    offset = decode_offset(cursor)
    page = batches[offset : offset + limit]
    more = offset + limit < len(batches)
    return BatchPage(
        items=[view.out(b) for b in page],
        next_cursor=encode_offset(offset + limit) if more else None,
    )


@router.get("/batches/{batch_id}", response_model=BatchOut)
def get_batch(batch_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request) -> BatchOut:
    batch = db.scalar(
        select(InventoryBatch).where(
            InventoryBatch.household_id == ctx.household_id, InventoryBatch.id == batch_id
        )
    )
    if batch is None:
        raise not_found("Package")
    return _View(ctx, request, db).out(batch)


def _encode_before(value: tuple[datetime, uuid.UUID]) -> str:
    raw = json.dumps([value[0].isoformat(), str(value[1])]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_before(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        stamp, row_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return datetime.fromisoformat(stamp), uuid.UUID(row_id)
    except (binascii.Error, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid cursor.") from exc


@router.get("/events", response_model=EventPage)
def get_events(
    ctx: HouseholdCtx,
    db: DbSession,
    batch_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    event_type: Annotated[list[EventType] | None, Query()] = None,
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> EventPage:
    """Stock history, newest first."""
    items, next_before = list_events(
        db,
        ctx.household_id,
        batch_id=batch_id,
        product_id=product_id,
        event_types=event_type,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        limit=limit,
        before=_decode_before(cursor) if cursor else None,
    )
    return EventPage(
        items=items,
        next_cursor=_encode_before(next_before) if next_before else None,  # type: ignore[arg-type]
    )


# ---- mutations -----------------------------------------------------------------------


@router.post("/batches", response_model=StockInResponse, status_code=201)
def stock_in(
    body: StockInRequest, ctx: HouseholdCtx, db: DbSession, request: Request, key: IdempotencyKey
) -> JSONResponse:
    """Add one or more packages (each package becomes its own batch)."""
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        batches, events = inventory.stock_in(db, view.actor, body)
        return 201, StockInResponse(
            batches=[view.out(b) for b in batches], event_ids=[e.id for e in events]
        )

    return view.mutate("stock_in", key, {"body": body.model_dump(mode="json")}, action)


def _remove_route(waste: bool) -> Callable[..., JSONResponse]:
    def handler(
        batch_id: uuid.UUID,
        body: RemoveRequest,
        ctx: HouseholdCtx,
        db: DbSession,
        request: Request,
        key: IdempotencyKey,
    ) -> JSONResponse:
        view = _View(ctx, request, db)

        def action() -> tuple[int, BaseModel]:
            batch, event = inventory.remove(db, view.actor, batch_id, body, waste=waste)
            return 200, BatchActionResponse(batch=view.out(batch), event_id=event.id)

        payload = {"batch_id": str(batch_id), "body": body.model_dump(mode="json")}
        return view.mutate("discard" if waste else "consume", key, payload, action)

    return handler


router.add_api_route(
    "/batches/{batch_id}/consume",
    _remove_route(waste=False),
    methods=["POST"],
    response_model=BatchActionResponse,
    summary="Use some or all of a package",
    operation_id="consume_batch",
)
router.add_api_route(
    "/batches/{batch_id}/discard",
    _remove_route(waste=True),
    methods=["POST"],
    response_model=BatchActionResponse,
    summary="Discard (waste) some or all of a package",
    operation_id="discard_batch",
)


@router.post("/batches/{batch_id}/move", response_model=MoveResponse)
def move_batch(
    batch_id: uuid.UUID,
    body: MoveRequest,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    key: IdempotencyKey,
) -> JSONResponse:
    """Move a whole package, or split part of it into a new package elsewhere."""
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        source, destination, events = inventory.move(db, view.actor, batch_id, body)
        return 200, MoveResponse(
            source=view.out(source),
            destination=view.out(destination),
            event_ids=[e.id for e in events],
        )

    payload = {"batch_id": str(batch_id), "body": body.model_dump(mode="json")}
    return view.mutate("move", key, payload, action)


@router.post("/batches/{batch_id}/correct", response_model=BatchActionResponse)
def correct_batch(
    batch_id: uuid.UUID,
    body: CorrectRequest,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    key: IdempotencyKey,
) -> JSONResponse:
    """Set the remaining amount with a reason (also used for quick estimate updates)."""
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        batch, event = inventory.correct(db, view.actor, batch_id, body)
        return 200, BatchActionResponse(batch=view.out(batch), event_id=event.id)

    payload = {"batch_id": str(batch_id), "body": body.model_dump(mode="json")}
    return view.mutate("correct", key, payload, action)


@router.patch("/batches/{batch_id}", response_model=BatchOut)
def update_batch(
    batch_id: uuid.UUID, body: BatchUpdate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> BatchOut:
    """Edit expiry, opened date, notes or the estimate flag (requires expected_version)."""
    view = _View(ctx, request, db)
    batch = inventory.update_metadata(db, view.actor, batch_id, body)
    result = view.out(batch)
    db.commit()
    return result
