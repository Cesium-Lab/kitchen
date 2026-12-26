"""Shopping trips (Checkpoint 6): a trip is a purchase receipt created by checkout.
Trips can be renamed or re-dated afterwards and carry receipt photos (D41, D46).

Receipt photos are household-only (unlike food-find photos, D37): receipts can show
card digits and spending. Prices are never read from photos.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, defer

from app.errors import ApiError, ErrorCode, not_found
from app.models import PurchaseLine, PurchaseReceipt, PurchaseReceiptImage
from app.schemas.shopping import ReceiptUpdate
from app.services.images import RECEIPT_MAX_EDGE, ImageRejected, process_image

MAX_IMAGES_PER_TRIP = 6


def get_receipt(
    db: Session, household_id: uuid.UUID, receipt_id: uuid.UUID, *, lock: bool = False
) -> PurchaseReceipt:
    stmt = select(PurchaseReceipt).where(
        PurchaseReceipt.household_id == household_id, PurchaseReceipt.id == receipt_id
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    receipt = db.scalar(stmt)
    if receipt is None:
        raise not_found("Shopping trip")
    return receipt


def update_receipt(
    db: Session,
    household_id: uuid.UUID,
    receipt_id: uuid.UUID,
    req: ReceiptUpdate,
    now: datetime,
) -> PurchaseReceipt:
    receipt = get_receipt(db, household_id, receipt_id, lock=True)
    fields = req.model_fields_set
    if "merchant" in fields:
        receipt.merchant = req.merchant
    if "occurred_at" in fields:
        if req.occurred_at is None:
            raise ApiError(
                422, ErrorCode.VALIDATION_ERROR, "A trip needs a date.", {"field": "occurred_at"}
            )
        if req.occurred_at > now:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "A trip can't be in the future.",
                {"field": "occurred_at"},
            )
        receipt.occurred_at = req.occurred_at
        # Grouped lines use the receipt's date for spending (spec §7.2).
        db.execute(
            update(PurchaseLine)
            .where(PurchaseLine.household_id == household_id, PurchaseLine.receipt_id == receipt.id)
            .values(occurred_at=req.occurred_at)
        )
    receipt.updated_at = now
    db.flush()
    return receipt


def images_by_receipt(
    db: Session, household_id: uuid.UUID, receipt_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[PurchaseReceiptImage]]:
    result: dict[uuid.UUID, list[PurchaseReceiptImage]] = defaultdict(list)
    if not receipt_ids:
        return result
    for image in db.scalars(
        select(PurchaseReceiptImage)
        .options(defer(PurchaseReceiptImage.data))
        .where(
            PurchaseReceiptImage.household_id == household_id,
            PurchaseReceiptImage.receipt_id.in_(list(receipt_ids)),
        )
        .order_by(PurchaseReceiptImage.created_at, PurchaseReceiptImage.id)
    ):
        result[image.receipt_id].append(image)
    return result


def add_image(
    db: Session, household_id: uuid.UUID, receipt_id: uuid.UUID, raw: bytes, user_id: uuid.UUID
) -> PurchaseReceiptImage:
    receipt = get_receipt(db, household_id, receipt_id, lock=True)  # serialises the count
    count = db.scalar(
        select(func.count())
        .select_from(PurchaseReceiptImage)
        .where(PurchaseReceiptImage.receipt_id == receipt.id)
    )
    if (count or 0) >= MAX_IMAGES_PER_TRIP:
        raise ApiError(
            409, ErrorCode.CONFLICT, f"A trip can have at most {MAX_IMAGES_PER_TRIP} photos."
        )
    try:
        processed = process_image(raw, max_edge=RECEIPT_MAX_EDGE)
    except ImageRejected as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, str(exc), {"field": "file"}) from exc
    image = PurchaseReceiptImage(
        household_id=household_id,
        receipt_id=receipt.id,
        content_type=processed.content_type,
        data=processed.data,
        byte_size=len(processed.data),
        width=processed.width,
        height=processed.height,
        sha256=processed.sha256,
        created_by=user_id,
    )
    db.add(image)
    db.flush()
    return image


def delete_image(
    db: Session, household_id: uuid.UUID, receipt_id: uuid.UUID, image_id: uuid.UUID
) -> None:
    image = db.scalar(
        select(PurchaseReceiptImage)
        .options(defer(PurchaseReceiptImage.data))
        .where(
            PurchaseReceiptImage.household_id == household_id,
            PurchaseReceiptImage.receipt_id == receipt_id,
            PurchaseReceiptImage.id == image_id,
        )
    )
    if image is None:
        raise not_found("Photo")
    db.delete(image)
    db.flush()


def get_image(db: Session, household_id: uuid.UUID, image_id: uuid.UUID) -> PurchaseReceiptImage:
    image = db.scalar(
        select(PurchaseReceiptImage).where(
            PurchaseReceiptImage.household_id == household_id, PurchaseReceiptImage.id == image_id
        )
    )
    if image is None:
        raise not_found("Photo")
    return image
