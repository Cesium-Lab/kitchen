"""Shopping trips: list, detail, edit, receipt photos (Checkpoint 6, D41, D46)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Request, Response, UploadFile, status
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_offset, encode_offset
from app.api.v1.inventory import _View
from app.auth.dependencies import DbSession, HouseholdContext, HouseholdCtx
from app.errors import ApiError, ErrorCode
from app.models import PurchaseReceipt, PurchaseReceiptImage, User
from app.schemas.shopping import (
    PurchaseLineOut,
    ReceiptImageOut,
    ReceiptOut,
    ReceiptPage,
    ReceiptUpdate,
)
from app.services import shopping, trips
from app.services.images import MAX_UPLOAD_BYTES
from app.services.units import canonical

router = APIRouter(prefix="/households/{household_id}", tags=["shopping trips"])


def _image_out(household_id: uuid.UUID, image: PurchaseReceiptImage) -> ReceiptImageOut:
    return ReceiptImageOut(
        id=image.id,
        url=f"/api/v1/households/{household_id}/purchase-images/{image.id}",
        width=image.width,
        height=image.height,
        created_at=image.created_at,
    )


def receipts_out(
    db: DbSession, ctx: HouseholdContext, receipts: list[PurchaseReceipt]
) -> list[ReceiptOut]:
    hid = ctx.household_id
    lines = shopping.receipt_lines(db, hid, [r.id for r in receipts])
    images = trips.images_by_receipt(db, hid, [r.id for r in receipts])
    names = (
        dict(
            db.execute(
                select(User.id, User.display_name).where(
                    User.id.in_({r.actor_user_id for r in receipts})
                )
            ).all()
        )
        if receipts
        else {}
    )
    by_receipt: dict[uuid.UUID, list[PurchaseLineOut]] = {r.id: [] for r in receipts}
    totals: dict[uuid.UUID, Decimal] = {}
    for line, product_id, product_name in lines:
        assert line.receipt_id is not None
        by_receipt[line.receipt_id].append(
            PurchaseLineOut(
                id=line.id,
                label=product_name or line.label or "",
                product_id=product_id,
                batch_id=line.batch_id,
                shopping_item_id=line.shopping_item_id,
                stocked=line.batch_id is not None,
                quantity=canonical(line.quantity) if line.quantity is not None else None,
                unit=line.unit,
                recorded_total=(
                    str(line.recorded_total) if line.recorded_total is not None else None
                ),
                currency=line.currency,
            )
        )
        if line.recorded_total is not None:
            totals[line.receipt_id] = totals.get(line.receipt_id, Decimal(0)) + line.recorded_total
    result: list[ReceiptOut] = []
    for receipt in receipts:
        receipt_lines = by_receipt[receipt.id]
        total = totals.get(receipt.id)
        result.append(
            ReceiptOut(
                id=receipt.id,
                merchant=receipt.merchant,
                occurred_at=receipt.occurred_at,
                updated_at=receipt.updated_at,
                actor_display_name=names.get(receipt.actor_user_id, ""),
                line_count=len(receipt_lines),
                priced_line_count=sum(1 for ln in receipt_lines if ln.recorded_total is not None),
                recorded_total=f"{total:.2f}" if total is not None else None,
                currency=ctx.household.currency if total is not None else None,
                lines=receipt_lines,
                images=[_image_out(hid, i) for i in images.get(receipt.id, [])],
            )
        )
    return result


@router.get("/purchases", response_model=ReceiptPage)
def list_purchases(
    ctx: HouseholdCtx, db: DbSession, limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> ReceiptPage:
    """Shopping trips (checkouts), newest first, with their lines and photos."""
    offset = decode_offset(cursor)
    receipts, more = shopping.receipts_page(db, ctx.household_id, offset, limit)
    return ReceiptPage(
        items=receipts_out(db, ctx, receipts),
        next_cursor=encode_offset(offset + limit) if more else None,
    )


@router.get("/purchases/{receipt_id}", response_model=ReceiptOut)
def get_purchase(receipt_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> ReceiptOut:
    receipt = trips.get_receipt(db, ctx.household_id, receipt_id)
    return receipts_out(db, ctx, [receipt])[0]


@router.patch("/purchases/{receipt_id}", response_model=ReceiptOut)
def update_purchase(
    receipt_id: uuid.UUID, body: ReceiptUpdate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> ReceiptOut:
    """Change the store or date. The date moves the trip's purchase lines with it."""
    view = _View(ctx, request, db)
    receipt = trips.update_receipt(db, ctx.household_id, receipt_id, body, view.now)
    db.commit()
    return receipts_out(db, ctx, [receipt])[0]


@router.post("/purchases/{receipt_id}/images", response_model=ReceiptImageOut, status_code=201)
async def upload_receipt_image(
    receipt_id: uuid.UUID, file: UploadFile, ctx: HouseholdCtx, db: DbSession
) -> ReceiptImageOut:
    """Attach a receipt photo (JPEG/PNG/WebP, up to 8 MB; at most 6 per trip). Stored
    re-encoded without metadata. Prices are not read from it."""
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ApiError(413, ErrorCode.PAYLOAD_TOO_LARGE, "The photo is too large (8 MB max).")

    def store() -> ReceiptImageOut:
        image = trips.add_image(db, ctx.household_id, receipt_id, raw, ctx.auth.user.id)
        out = _image_out(ctx.household_id, image)
        db.commit()
        return out

    return await run_in_threadpool(store)


@router.delete(
    "/purchases/{receipt_id}/images/{image_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_receipt_image(
    receipt_id: uuid.UUID, image_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession
) -> Response:
    trips.delete_image(db, ctx.household_id, receipt_id, image_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/purchase-images/{image_id}",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "The receipt photo"}},
)
def get_receipt_image(image_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> Response:
    """Household members only (D46): receipts can show card digits and spending."""
    image = trips.get_image(db, ctx.household_id, image_id)
    return Response(
        content=image.data,
        media_type=image.content_type,
        headers={
            "Content-Disposition": "inline",
            "Content-Security-Policy": "default-src 'none'",
        },
    )
