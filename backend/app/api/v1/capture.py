"""Barcode lookup, scan sessions, leftovers, reminders, food finds and the dashboard."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import defer
from starlette.concurrency import run_in_threadpool

from app.api.idempotent import IdempotencyKey
from app.api.v1.inventory import _View
from app.api.v1.shopping import low_stock_out
from app.auth.dependencies import CurrentAuth, DbSession, HouseholdContext, HouseholdCtx
from app.errors import ApiError, ErrorCode, not_found
from app.integrations.product_lookup import ProductLookup
from app.models import (
    FoodFind,
    FoodFindImage,
    InventoryBatch,
    Location,
    Product,
    ScanSession,
    ScanSessionItem,
)
from app.schemas.capture import (
    BarcodeLookupOut,
    Candidate,
    DashboardOut,
    ExpiringItem,
    FoodFindCreate,
    FoodFindImageOut,
    FoodFindList,
    FoodFindOut,
    FoodFindUpdate,
    LeftoverCreate,
    LeftoverResponse,
    ReminderOut,
    RemindersOut,
    ScanCommitResponse,
    ScanItemAdd,
    ScanItemOut,
    ScanItemUpdate,
    ScanSessionOut,
)
from app.schemas.catalog import ProductOut
from app.services import capture, scanning, shopping
from app.services.barcodes import ScanFormat
from app.services.expiry import BUCKET_ORDER
from app.services.images import MAX_UPLOAD_BYTES, ImageRejected, process_image
from app.services.inventory import active_batches

MAX_IMAGES_PER_FIND = 4

router = APIRouter(prefix="/households/{household_id}")

BarcodeParam = Annotated[str, Path(min_length=1, max_length=32)]


def _lookup(request: Request) -> tuple[ProductLookup, bool, scanning.LookupRateLimiter]:
    return (
        request.app.state.product_lookup,
        request.app.state.settings.product_lookup_enabled,
        request.app.state.lookup_limiter,
    )


# ---- barcodes ------------------------------------------------------------------------------


@router.get("/barcodes/{barcode}", response_model=BarcodeLookupOut, tags=["scanning"])
def lookup_barcode(
    barcode: BarcodeParam,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    format: ScanFormat | None = None,
) -> BarcodeLookupOut:
    """Local match first (no network); then cache/provider when lookup is enabled."""
    view = _View(ctx, request, db)
    provider, enabled, limiter = _lookup(request)
    normalized = scanning.normalize_or_422(barcode, format)
    result = scanning.resolve(
        db, ctx.household_id, normalized, provider, enabled, limiter, view.now
    )
    db.commit()  # persist cache entries
    return BarcodeLookupOut(
        normalized_barcode=result.normalized,
        status=result.status,
        product=ProductOut.model_validate(result.product) if result.product else None,
        candidate=Candidate(**result.candidate.as_json()) if result.candidate else None,
    )


# ---- scan sessions -------------------------------------------------------------------------


def _item_out(
    db: DbSession, item: ScanSessionItem, lookup_status: str | None = None
) -> ScanItemOut:
    product = db.get(Product, item.product_id) if item.product_id else None
    if lookup_status is None:
        lookup_status = (
            "local"
            if product is not None and product.barcode == item.normalized_barcode
            else ("cached" if item.candidate else None)
        )
    return ScanItemOut(
        id=item.id,
        raw_code=item.raw_code,
        normalized_barcode=item.normalized_barcode,
        product=ProductOut.model_validate(product) if product else None,
        candidate=Candidate(**item.candidate) if item.candidate else None,
        lookup_status=lookup_status,
        quantity_mode=item.quantity_mode,
        quantity=str(item.quantity) if item.quantity is not None else None,
        quantity_estimated=item.quantity_estimated,
        expires_on=item.expires_on,
        location_id=item.location_id,
        count=item.count,
        ready=scanning.item_ready(item),
    )


def _session_out(db: DbSession, session: ScanSession) -> ScanSessionOut:
    return ScanSessionOut(
        id=session.id,
        status=session.status,
        items=[_item_out(db, i) for i in scanning.items(db, session)],
        created_at=session.created_at,
        committed_at=session.committed_at,
    )


@router.post("/scan-sessions", response_model=ScanSessionOut, status_code=201, tags=["scanning"])
def open_session(ctx: HouseholdCtx, db: DbSession) -> ScanSessionOut:
    session = ScanSession(household_id=ctx.household_id, actor_user_id=ctx.auth.user.id)
    db.add(session)
    db.flush()
    db.refresh(session)
    out = _session_out(db, session)
    db.commit()
    return out


@router.get("/scan-sessions/{session_id}", response_model=ScanSessionOut, tags=["scanning"])
def get_session(session_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> ScanSessionOut:
    return _session_out(db, scanning.get_session(db, ctx.household_id, session_id))


@router.delete("/scan-sessions/{session_id}", status_code=204, tags=["scanning"])
def abandon_session(
    session_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    scanning.abandon(db, _View(ctx, request, db).actor, session_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/scan-sessions/{session_id}/items",
    response_model=ScanItemOut,
    status_code=201,
    tags=["scanning"],
)
def add_scan_item(
    session_id: uuid.UUID, body: ScanItemAdd, ctx: HouseholdCtx, db: DbSession, request: Request
) -> ScanItemOut:
    """Add a scanned or typed code. The same code again increments its count."""
    provider, enabled, limiter = _lookup(request)
    item, lookup_status = scanning.add_item(
        db, _View(ctx, request, db).actor, session_id, body, provider, enabled, limiter
    )
    out = _item_out(db, item, lookup_status)
    db.commit()
    return out


@router.patch(
    "/scan-sessions/{session_id}/items/{item_id}", response_model=ScanItemOut, tags=["scanning"]
)
def update_scan_item(
    session_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ScanItemUpdate,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
) -> ScanItemOut:
    item = scanning.update_item(db, _View(ctx, request, db).actor, session_id, item_id, body)
    out = _item_out(db, item)
    db.commit()
    return out


@router.delete("/scan-sessions/{session_id}/items/{item_id}", status_code=204, tags=["scanning"])
def remove_scan_item(
    session_id: uuid.UUID, item_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    scanning.remove_item(db, _View(ctx, request, db).actor, session_id, item_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/scan-sessions/{session_id}/commit", response_model=ScanCommitResponse, tags=["scanning"]
)
def commit_session(
    session_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request, key: IdempotencyKey
) -> JSONResponse:
    """Stock every reviewed item at once (all or nothing)."""
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        session, batches, events = scanning.commit(db, view.actor, session_id)
        return 200, ScanCommitResponse(
            session=_session_out(db, session),
            batches=[view.out(b) for b in batches],
            event_ids=[e.id for e in events],
        )

    return view.mutate("scan_commit", key, {"session_id": str(session_id)}, action)


# ---- leftovers and reminders ---------------------------------------------------------------


@router.post("/leftovers", response_model=LeftoverResponse, status_code=201, tags=["leftovers"])
def add_leftover(
    body: LeftoverCreate, ctx: HouseholdCtx, db: DbSession, request: Request, key: IdempotencyKey
) -> JSONResponse:
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        product, batch, event = capture.add_leftover(db, view.actor, body)
        return 201, LeftoverResponse(
            product=ProductOut.model_validate(product), batch=view.out(batch), event_id=event.id
        )

    return view.mutate("leftover", key, {"body": body.model_dump(mode="json")}, action)


def _reminder_out(
    view: _View, rows: list[tuple[InventoryBatch, Product, Location]]
) -> list[ReminderOut]:
    return [
        ReminderOut(batch=view.out(b), product_id=p.id, product_name=p.name, location_name=loc.name)
        for b, p, loc in rows
    ]


@router.get("/reminders", response_model=RemindersOut, tags=["leftovers"])
def get_reminders(ctx: HouseholdCtx, db: DbSession, request: Request) -> RemindersOut:
    view = _View(ctx, request, db)
    due, upcoming = capture.reminders(db, ctx.household_id, view.today)
    return RemindersOut(
        today=view.today,
        due_count=len(due),
        due=_reminder_out(view, due),
        upcoming=_reminder_out(view, upcoming),
    )


# ---- food finds ----------------------------------------------------------------------------


def _images_by_find(
    db: DbSession, find_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[FoodFindImage]]:
    """Image metadata for many finds in one query (photo bytes are not loaded)."""
    grouped: dict[uuid.UUID, list[FoodFindImage]] = {fid: [] for fid in find_ids}
    if not find_ids:
        return grouped
    rows = db.scalars(
        select(FoodFindImage)
        .options(defer(FoodFindImage.data))
        .where(FoodFindImage.food_find_id.in_(find_ids))
        .order_by(FoodFindImage.created_at, FoodFindImage.id)
    ).all()
    for image in rows:
        grouped[image.food_find_id].append(image)
    return grouped


def _image_out(image: FoodFindImage) -> FoodFindImageOut:
    return FoodFindImageOut(
        id=image.id,
        url=f"/api/v1/food-find-images/{image.id}",
        width=image.width,
        height=image.height,
    )


def _finds_out(db: DbSession, finds: list[FoodFind], view: _View) -> list[FoodFindOut]:
    images = _images_by_find(db, [f.id for f in finds])
    return [
        FoodFindOut(
            id=find.id,
            title=find.title,
            location_text=find.location_text,
            starts_at=find.starts_at,
            ends_at=find.ends_at,
            notes=find.notes,
            status=find.status,
            happening_now=capture.happening_now(find, view.now),
            images=[_image_out(i) for i in images[find.id]],
            created_at=find.created_at,
        )
        for find in finds
    ]


def _find_out(db: DbSession, find: FoodFind, view: _View) -> FoodFindOut:
    return _finds_out(db, [find], view)[0]


@router.get("/food-finds", response_model=FoodFindList, tags=["food finds"])
def list_food_finds(
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    scope: Literal["upcoming", "recent"] = "upcoming",
) -> FoodFindList:
    view = _View(ctx, request, db)
    return FoodFindList(
        items=[*_finds_out(db, capture.list_finds(db, ctx.household_id, scope, view.now), view)]
    )


@router.post("/food-finds", response_model=FoodFindOut, status_code=201, tags=["food finds"])
def create_food_find(
    body: FoodFindCreate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> FoodFindOut:
    view = _View(ctx, request, db)
    find = capture.create_find(db, view.actor, body)
    db.refresh(find)
    out = _find_out(db, find, view)
    db.commit()
    return out


@router.patch("/food-finds/{find_id}", response_model=FoodFindOut, tags=["food finds"])
def update_food_find(
    find_id: uuid.UUID, body: FoodFindUpdate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> FoodFindOut:
    view = _View(ctx, request, db)
    find = capture.update_find(db, ctx.household_id, find_id, body)
    out = _find_out(db, find, view)
    db.commit()
    return out


@router.delete("/food-finds/{find_id}", status_code=204, tags=["food finds"])
def archive_food_find(
    find_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    capture.archive_find(db, ctx.household_id, find_id, _View(ctx, request, db).now)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/food-finds/{find_id}/images",
    response_model=FoodFindImageOut,
    status_code=201,
    tags=["food finds"],
    responses={413: {"description": "Photo too large"}},
)
async def upload_food_find_image(
    find_id: uuid.UUID, file: UploadFile, ctx: HouseholdCtx, db: DbSession, request: Request
) -> FoodFindImageOut:
    """Attach a photo (JPEG/PNG/WebP, up to 8 MB). Stored re-encoded without metadata."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES + 64 * 1024:
        raise ApiError(413, ErrorCode.PAYLOAD_TOO_LARGE, "The photo is too large (8 MB max).")
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ApiError(413, ErrorCode.PAYLOAD_TOO_LARGE, "The photo is too large (8 MB max).")
    return await run_in_threadpool(_store_image, find_id, raw, ctx, db, request)


def _store_image(
    find_id: uuid.UUID, raw: bytes, ctx: HouseholdContext, db: DbSession, request: Request
) -> FoodFindImageOut:
    find = capture.get_find(db, ctx.household_id, find_id)
    count = db.scalar(
        select(func.count()).select_from(FoodFindImage).where(FoodFindImage.food_find_id == find.id)
    )
    if (count or 0) >= MAX_IMAGES_PER_FIND:
        raise ApiError(
            409, ErrorCode.CONFLICT, f"A food find can have at most {MAX_IMAGES_PER_FIND} photos."
        )
    try:
        processed = process_image(raw)
    except ImageRejected as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, str(exc), {"field": "file"}) from exc
    image = FoodFindImage(
        household_id=ctx.household_id,
        food_find_id=find.id,
        content_type=processed.content_type,
        data=processed.data,
        byte_size=len(processed.data),
        width=processed.width,
        height=processed.height,
        sha256=processed.sha256,
        created_by=ctx.auth.user.id,
    )
    db.add(image)
    db.flush()
    out = _image_out(image)
    db.commit()
    return out


@router.delete("/food-finds/{find_id}/images/{image_id}", status_code=204, tags=["food finds"])
def delete_food_find_image(
    find_id: uuid.UUID, image_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession
) -> Response:
    image = db.scalar(
        select(FoodFindImage).where(
            FoodFindImage.household_id == ctx.household_id,
            FoodFindImage.food_find_id == find_id,
            FoodFindImage.id == image_id,
        )
    )
    if image is None:
        raise not_found("Photo")
    db.delete(image)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


images_router = APIRouter(tags=["food finds"])


@images_router.get(
    "/food-find-images/{image_id}",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "The photo"}},
)
def get_food_find_image(image_id: uuid.UUID, auth: CurrentAuth, db: DbSession) -> Response:
    """Any signed-in user may view a food-find photo by its ID (owner decision D37).
    Signed-out requests get 401. IDs are random UUIDs, so they aren't guessable."""
    image = db.get(FoodFindImage, image_id)
    if image is None:
        raise not_found("Photo")
    return Response(
        content=image.data,
        media_type=image.content_type,
        headers={"Content-Disposition": "inline", "Content-Security-Policy": "default-src 'none'"},
    )


# ---- dashboard -----------------------------------------------------------------------------

URGENT = ("past", "today", "within_3_days", "within_warning")


@router.get("/dashboard", response_model=DashboardOut, tags=["dashboard"])
def dashboard(ctx: HouseholdCtx, db: DbSession, request: Request) -> DashboardOut:
    """Stock and expiry summary, due reminders, today's food finds and low stock."""
    view = _View(ctx, request, db)
    batches = active_batches(db, ctx.household_id)
    names = dict(
        db.execute(
            select(Product.id, Product.name).where(Product.household_id == ctx.household_id)
        ).all()
    )
    outs = [(b, view.out(b)) for b in batches]
    counts = {bucket: 0 for bucket in BUCKET_ORDER}
    for _, out in outs:
        counts[out.expiry_bucket] += 1
    urgent = sorted(
        (o for _, o in outs if o.expiry_bucket in URGENT),
        key=lambda o: (BUCKET_ORDER[o.expiry_bucket], o.expires_on or o.created_at.date()),
    )
    due, _ = capture.reminders(db, ctx.household_id, view.today)
    low = shopping.low_stock(db, ctx.household_id)
    return DashboardOut(
        today=view.today,
        products_in_stock=len({b.product_id for b in batches}),
        active_packages=len(batches),
        unknown_amount_packages=sum(1 for b in batches if b.quantity_mode == "unknown"),
        expiry_counts=counts,
        expiring_soon=[
            ExpiringItem(product_id=o.product_id, product_name=names.get(o.product_id, ""), batch=o)
            for o in urgent[:8]
        ],
        reminders_due=_reminder_out(view, due),
        reminders_due_count=len(due),
        food_finds_today=[*_finds_out(db, capture.finds_today(db, ctx.household, view.now), view)],
        low_stock=[low_stock_out(r) for r in low[:8]],
        low_stock_count=len(low),
    )
