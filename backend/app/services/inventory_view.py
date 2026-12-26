"""Read models for inventory: package output, combined product rows, history."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from sqlalchemy import or_, select, tuple_
from sqlalchemy.orm import Session

from app.models import Household, InventoryBatch, Product, StockEvent, User
from app.schemas.catalog import ProductOut
from app.schemas.inventory import BatchOut, EventOut, InventoryRow
from app.services.catalog import escape_like
from app.services.expiry import BUCKET_ORDER, ExpiryBucket, classify, days_until
from app.services.inventory import fefo_key
from app.services.units import canonical

QUARTER = Decimal("0.25")


def _dec(value: Decimal | None) -> str | None:
    return None if value is None else canonical(value)


def batch_out(batch: InventoryBatch, unit: str, today: date, warning_days: int) -> BatchOut:
    return BatchOut(
        id=batch.id,
        product_id=batch.product_id,
        location_id=batch.location_id,
        quantity_mode=batch.quantity_mode,
        quantity_remaining=_dec(batch.quantity_remaining),
        unit=unit,
        quantity_estimated=batch.quantity_estimated,
        status=batch.status,
        purchased_at=batch.purchased_at,
        expires_on=batch.expires_on,
        opened_at=batch.opened_at,
        origin_batch_id=batch.origin_batch_id,
        remind_on=batch.remind_on,
        version=batch.version,
        notes=batch.notes,
        expiry_bucket=classify(batch.expires_on, today, warning_days),
        days_until_expiry=days_until(batch.expires_on, today),
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


def approx_packages(total: Decimal, package_quantity: Decimal | None) -> str | None:
    if package_quantity is None or package_quantity <= 0:
        return None
    quarters = (total / package_quantity / QUARTER).quantize(Decimal(1), rounding=ROUND_HALF_EVEN)
    return str((quarters * QUARTER).normalize()) if quarters > 0 else "0"


def inventory_rows(
    db: Session,
    household: Household,
    today: date,
    *,
    search: str | None,
    category_id: Sequence[uuid.UUID] | None,
    location_id: Sequence[uuid.UUID] | None,
    expiry: Sequence[ExpiryBucket] | None,
    sort: str,
) -> list[InventoryRow]:
    """All in-stock products as combined rows. Household inventories are small
    (hundreds of products), so rows are assembled in memory and paged by offset."""
    product_stmt = select(Product).where(Product.household_id == household.id)
    if search:
        pattern = f"%{escape_like(search.strip())}%"
        product_stmt = product_stmt.where(
            or_(Product.name.ilike(pattern, escape="\\"), Product.brand.ilike(pattern, escape="\\"))
        )
    if category_id:
        product_stmt = product_stmt.where(Product.category_id.in_(category_id))
    products = {p.id: p for p in db.scalars(product_stmt).all()}
    if not products:
        return []

    batch_stmt = select(InventoryBatch).where(
        InventoryBatch.household_id == household.id,
        InventoryBatch.status == "active",
        InventoryBatch.product_id.in_(products),
    )
    if location_id:
        batch_stmt = batch_stmt.where(InventoryBatch.location_id.in_(location_id))
    grouped: dict[uuid.UUID, list[InventoryBatch]] = defaultdict(list)
    for batch in db.scalars(batch_stmt).all():
        grouped[batch.product_id].append(batch)

    rows: list[InventoryRow] = []
    for product_id, batches in grouped.items():
        product = products[product_id]
        batches.sort(key=fefo_key)
        measured = [b for b in batches if b.quantity_mode == "measured"]
        total = sum((b.quantity_remaining or Decimal(0) for b in measured), Decimal(0))
        packages = [
            batch_out(b, product.base_unit, today, household.expiry_warning_days) for b in batches
        ]
        bucket: ExpiryBucket = min(
            (p.expiry_bucket for p in packages), key=BUCKET_ORDER.__getitem__
        )
        if expiry and not any(p.expiry_bucket in expiry for p in packages):
            continue
        dated = [b.expires_on for b in batches if b.expires_on is not None]
        rows.append(
            InventoryRow(
                product=ProductOut.model_validate(product),
                measured_total=canonical(total) if measured else None,
                unit=product.base_unit,
                any_estimated=any(b.quantity_estimated for b in measured),
                package_count=len(batches),
                unknown_package_count=len(batches) - len(measured),
                approx_packages=approx_packages(total, product.package_quantity)
                if measured
                else None,
                earliest_expiry=min(dated) if dated else None,
                expiry_bucket=bucket,
                packages=packages,
            )
        )
    if sort == "name":
        rows.sort(key=lambda r: (r.product.name.lower(), str(r.product.id)))
    elif sort == "name_desc":
        rows.sort(key=lambda r: (r.product.name.lower(), str(r.product.id)), reverse=True)
    elif sort == "recent":
        rows.sort(
            key=lambda r: (max(p.created_at for p in r.packages), str(r.product.id)), reverse=True
        )
    elif sort == "packages":
        rows.sort(key=lambda r: (-r.package_count, r.product.name.lower(), str(r.product.id)))
    else:  # expiry: most urgent first; unknown last; then soonest date; then name
        rows.sort(
            key=lambda r: (
                BUCKET_ORDER[r.expiry_bucket],
                r.earliest_expiry or date.max,
                r.product.name.lower(),
                str(r.product.id),
            )
        )
    return rows


def list_events(
    db: Session,
    household_id: uuid.UUID,
    *,
    batch_id: uuid.UUID | None,
    product_id: uuid.UUID | None,
    event_types: Sequence[str] | None,
    occurred_from: object | None,
    occurred_to: object | None,
    limit: int,
    before: tuple[object, uuid.UUID] | None,
) -> tuple[list[EventOut], tuple[object, uuid.UUID] | None]:
    stmt = (
        select(StockEvent, User.display_name)
        .join(User, User.id == StockEvent.actor_user_id)
        .where(StockEvent.household_id == household_id)
    )
    if batch_id is not None:
        stmt = stmt.where(StockEvent.batch_id == batch_id)
    if product_id is not None:
        stmt = stmt.where(StockEvent.product_id == product_id)
    if event_types:
        stmt = stmt.where(StockEvent.event_type.in_(event_types))
    if occurred_from is not None:
        stmt = stmt.where(StockEvent.occurred_at >= occurred_from)
    if occurred_to is not None:
        stmt = stmt.where(StockEvent.occurred_at < occurred_to)
    if before is not None:
        stmt = stmt.where(tuple_(StockEvent.occurred_at, StockEvent.id) < tuple_(*before))
    rows = db.execute(
        stmt.order_by(StockEvent.occurred_at.desc(), StockEvent.id.desc()).limit(limit + 1)
    ).all()
    items = [
        EventOut(
            id=e.id,
            batch_id=e.batch_id,
            product_id=e.product_id,
            event_type=e.event_type,
            delta=_dec(e.delta),
            unit=e.unit,
            previous_quantity=_dec(e.previous_quantity),
            resulting_quantity=_dec(e.resulting_quantity),
            reason=e.reason,
            related_event_group=e.related_event_group,
            actor_user_id=e.actor_user_id,
            actor_display_name=name,
            occurred_at=e.occurred_at,
        )
        for e, name in rows[:limit]
    ]
    next_before = (
        (rows[limit - 1][0].occurred_at, rows[limit - 1][0].id) if len(rows) > limit else None
    )
    return items, next_before
