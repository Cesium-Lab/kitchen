"""Stock mutations: the only code that changes batch balances (spec §4.1-§4.3).

Every operation runs inside the caller's transaction:

* lock affected batches with ``SELECT ... FOR UPDATE``;
* check the client's ``expected_version`` (409 STALE_BATCH_VERSION);
* recompute amounts and bounds under the lock, never trusting the client's preview;
* update the batch and append stock events together.

Deltas are signed: removals (consume, waste, move_out) are negative.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode, not_found
from app.models import Household, InventoryBatch, Location, Product, PurchaseLine, StockEvent
from app.schemas.inventory import (
    BatchUpdate,
    CorrectRequest,
    MoveRequest,
    RemoveRequest,
    StockInRequest,
)
from app.services.units import SCALE, BaseUnit, UnitError, parse_quantity, to_base

ZERO = Decimal(0)


@dataclass(frozen=True)
class Actor:
    household: Household
    user_id: uuid.UUID
    now: datetime


def _validation(message: str, field: str | None = None) -> ApiError:
    return ApiError(422, ErrorCode.VALIDATION_ERROR, message, {"field": field} if field else None)


def _convert(quantity: str, unit: str, base: BaseUnit, field: str) -> Decimal:
    try:
        return to_base(parse_quantity(quantity), unit, base)
    except UnitError as exc:
        raise _validation(str(exc), field) from exc


def _event(
    actor: Actor,
    batch: InventoryBatch,
    event_type: str,
    base_unit: str,
    *,
    previous: Decimal | None,
    resulting: Decimal | None,
    reason: str | None = None,
    group: uuid.UUID | None = None,
) -> StockEvent:
    measured = batch.quantity_mode == "measured"
    delta = (resulting or ZERO) - (previous or ZERO) if measured else None
    return StockEvent(
        id=uuid.uuid4(),
        household_id=batch.household_id,
        batch_id=batch.id,
        product_id=batch.product_id,
        event_type=event_type,
        delta=delta,
        unit=base_unit if measured else None,
        previous_quantity=previous if measured else None,
        resulting_quantity=resulting if measured else None,
        actor_user_id=actor.user_id,
        reason=reason,
        related_event_group=group,
        occurred_at=actor.now,
    )


def require_usable[T: (Product, Location)](
    db: Session,
    model: type[T],
    household_id: uuid.UUID,
    entity_id: uuid.UUID,
    field: str,
    *,
    lock_share: bool = False,
) -> T:
    stmt = select(model).where(model.household_id == household_id, model.id == entity_id)
    if lock_share:
        # Blocks a concurrent base-unit change until this transaction ends.
        stmt = stmt.with_for_update(read=True)
    entity = db.scalar(stmt)
    if entity is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"{model.__name__} not found.", {"field": field})
    if entity.archived_at is not None:
        raise _validation(f"{model.__name__} is archived.", field)
    return entity


def _split_total(total_cents: int, parts: int) -> list[int]:
    """Split exactly: equal shares, remainder on the last package."""
    share = total_cents // parts
    return [share] * (parts - 1) + [total_cents - share * (parts - 1)]


def lock_batch(
    db: Session, household_id: uuid.UUID, batch_id: uuid.UUID
) -> tuple[InventoryBatch, Product]:
    batch = db.scalar(
        select(InventoryBatch)
        .where(InventoryBatch.household_id == household_id, InventoryBatch.id == batch_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if batch is None:
        raise not_found("Package")
    product = db.scalar(
        select(Product).where(Product.household_id == household_id, Product.id == batch.product_id)
    )
    if product is None:  # composite FK makes this unreachable
        raise not_found("Product")
    return batch, product


def _check_version(batch: InventoryBatch, expected: int) -> None:
    if batch.version != expected:
        raise ApiError(
            409,
            ErrorCode.STALE_BATCH_VERSION,
            "Inventory changed. Refresh and review before retrying.",
            {"current_version": batch.version},
        )


def _check_active(batch: InventoryBatch) -> None:
    if batch.status != "active":
        raise ApiError(
            409,
            ErrorCode.BATCH_NOT_ACTIVE,
            "This package is no longer in stock.",
            {"status": batch.status},
        )


# ---- stock in ---------------------------------------------------------------------------


def stock_in(
    db: Session,
    actor: Actor,
    req: StockInRequest,
    *,
    receipt_id: uuid.UUID | None = None,
    shopping_item_id: uuid.UUID | None = None,
) -> tuple[list[InventoryBatch], list[StockEvent]]:
    hid = actor.household.id
    product = require_usable(db, Product, hid, req.product_id, "product_id", lock_share=True)
    assert isinstance(product, Product)
    require_usable(db, Location, hid, req.location_id, "location_id")
    base: BaseUnit = product.base_unit  # type: ignore[assignment]  # DB CHECK guarantees it

    per_package: Decimal | None = None
    if req.quantity_mode == "measured":
        assert req.quantity is not None
        assert req.unit is not None
        per_package = _convert(req.quantity, req.unit, base, "quantity")

    total_cents: int | None = None
    currency: str | None = None
    if req.purchase_total is not None:
        currency = req.purchase_currency or actor.household.currency
        if currency != actor.household.currency:
            raise _validation(
                f"Only the household currency ({actor.household.currency}) is supported.",
                "purchase_currency",
            )
        total_cents = int(Decimal(req.purchase_total) * 100)

    purchased_at = req.purchased_at or (actor.now if req.kind == "purchase" else None)
    group = uuid.uuid4() if req.package_count > 1 else None
    shares = _split_total(total_cents, req.package_count) if total_cents is not None else None

    batches: list[InventoryBatch] = []
    events: list[StockEvent] = []
    for i in range(req.package_count):
        batch = InventoryBatch(
            id=uuid.uuid4(),
            household_id=hid,
            product_id=product.id,
            location_id=req.location_id,
            quantity_mode=req.quantity_mode,
            quantity_remaining=per_package,
            quantity_estimated=req.quantity_estimated if per_package is not None else False,
            status="active",
            purchased_at=purchased_at,
            expires_on=req.expires_on,
            opened_at=req.opened_at,
            remind_on=req.remind_on,
            version=1,
            notes=req.notes,
        )
        db.add(batch)
        batches.append(batch)
        events.append(
            _event(
                actor,
                batch,
                "stock_in",
                base,
                previous=ZERO,
                resulting=per_package,
                group=group,
                reason=None if req.kind == "purchase" else req.kind,
            )
        )
        if req.kind == "purchase":
            db.add(
                PurchaseLine(
                    household_id=hid,
                    batch_id=batch.id,
                    receipt_id=receipt_id,
                    shopping_item_id=shopping_item_id,
                    occurred_at=purchased_at or actor.now,
                    quantity=per_package,
                    unit=base if per_package is not None else None,
                    recorded_total=Decimal(shares[i]) / 100 if shares is not None else None,
                    currency=currency,
                )
            )
    db.flush()  # batches before events (FK)
    db.add_all(events)
    db.flush()
    return batches, events


# ---- consume / discard --------------------------------------------------------------------


def remove(
    db: Session, actor: Actor, batch_id: uuid.UUID, req: RemoveRequest, *, waste: bool
) -> tuple[InventoryBatch, StockEvent]:
    batch, product = lock_batch(db, actor.household.id, batch_id)
    _check_version(batch, req.expected_version)
    _check_active(batch)
    base: BaseUnit = product.base_unit  # type: ignore[assignment]
    closed_status = "discarded" if waste else "depleted"

    if batch.quantity_mode == "unknown":
        if not req.close_unknown:
            raise _validation(
                "This package has no measured amount; it can only be marked used up or "
                "discarded as a whole (close_unknown).",
                "close_unknown",
            )
        batch.status = closed_status
        batch.version += 1
        outcome = "discarded" if waste else "used_up"
        reason = f"{outcome}: {req.reason}" if req.reason else outcome
        event = _event(
            actor, batch, "unknown_close", base, previous=None, resulting=None, reason=reason
        )
    else:
        if req.close_unknown:
            raise _validation(
                "close_unknown applies only to unknown-quantity packages.", "close_unknown"
            )
        current = batch.quantity_remaining or ZERO
        amount = (
            current
            if req.all_remaining
            else _convert(req.quantity or "", req.unit or "", base, "quantity")
        )
        if amount > current:
            raise ApiError(
                409,
                ErrorCode.INSUFFICIENT_STOCK,
                "That's more than this package has left.",
                {"available": str(current), "unit": base},
            )
        resulting = current - amount
        batch.quantity_remaining = resulting
        if resulting == ZERO:
            batch.status = closed_status
        batch.version += 1
        event = _event(
            actor,
            batch,
            "waste" if waste else "consume",
            base,
            previous=current,
            resulting=resulting,
            reason=req.reason,
        )
    db.add(event)
    db.flush()
    return batch, event


def consume_locked(
    db: Session,
    actor: Actor,
    batch: InventoryBatch,
    base_unit: str,
    amount: Decimal,
    *,
    recipe_cook_id: uuid.UUID,
) -> StockEvent:
    """Recipe deduction from a batch the caller already locked and validated (active,
    measured, version checked, ``amount`` <= remaining)."""
    current = batch.quantity_remaining or ZERO
    if batch.quantity_mode != "measured" or batch.status != "active" or amount > current:
        raise ApiError(
            409,
            ErrorCode.INSUFFICIENT_STOCK,
            "That's more than this package has left.",
            {"available": str(current), "unit": base_unit, "batch_id": str(batch.id)},
        )
    resulting = current - amount
    batch.quantity_remaining = resulting
    if resulting == ZERO:
        batch.status = "depleted"
    batch.version += 1
    event = _event(actor, batch, "consume", base_unit, previous=current, resulting=resulting)
    event.recipe_cook_id = recipe_cook_id
    db.add(event)
    return event


# ---- move ------------------------------------------------------------------------------


def move(
    db: Session, actor: Actor, batch_id: uuid.UUID, req: MoveRequest
) -> tuple[InventoryBatch, InventoryBatch, list[StockEvent]]:
    hid = actor.household.id
    batch, product = lock_batch(db, hid, batch_id)
    _check_version(batch, req.expected_version)
    _check_active(batch)
    require_usable(db, Location, hid, req.destination_location_id, "destination_location_id")
    if req.destination_location_id == batch.location_id:
        raise _validation("The package is already in that location.", "destination_location_id")
    base: BaseUnit = product.base_unit  # type: ignore[assignment]

    if batch.quantity_mode == "unknown":
        if not req.all_remaining:
            raise _validation(
                "Unknown-quantity packages can only be moved whole (all_remaining).", "quantity"
            )
        amount: Decimal | None = None
        current: Decimal | None = None
    else:
        current = batch.quantity_remaining or ZERO
        amount = (
            current
            if req.all_remaining
            else _convert(req.quantity or "", req.unit or "", base, "quantity")
        )
        if amount > current:
            raise ApiError(
                409,
                ErrorCode.INSUFFICIENT_STOCK,
                "That's more than this package has left.",
                {"available": str(current), "unit": base},
            )

    destination = InventoryBatch(
        id=uuid.uuid4(),
        household_id=hid,
        product_id=batch.product_id,
        location_id=req.destination_location_id,
        quantity_mode=batch.quantity_mode,
        quantity_remaining=amount,
        quantity_estimated=batch.quantity_estimated,
        status="active",
        purchased_at=batch.purchased_at,
        expires_on=batch.expires_on,
        opened_at=batch.opened_at,
        origin_batch_id=batch.origin_batch_id or batch.id,
        remind_on=batch.remind_on,
        recipe_cook_id=batch.recipe_cook_id,
        version=1,
        notes=batch.notes,
    )
    db.add(destination)

    resulting = None if current is None or amount is None else current - amount
    if batch.quantity_mode == "unknown" or resulting == ZERO:
        batch.status = "closed"
        batch.quantity_remaining = None if batch.quantity_mode == "unknown" else ZERO
    else:
        batch.quantity_remaining = resulting
    batch.version += 1

    group = uuid.uuid4()
    out_event = _event(
        actor, batch, "move_out", base, previous=current, resulting=resulting, group=group
    )
    in_event = _event(
        actor, destination, "move_in", base, previous=ZERO, resulting=amount, group=group
    )
    db.flush()
    db.add_all([out_event, in_event])
    db.flush()
    return batch, destination, [out_event, in_event]


# ---- correct ---------------------------------------------------------------------------


def correct(
    db: Session, actor: Actor, batch_id: uuid.UUID, req: CorrectRequest
) -> tuple[InventoryBatch, StockEvent]:
    batch, product = lock_batch(db, actor.household.id, batch_id)
    _check_version(batch, req.expected_version)
    _check_active(batch)
    base: BaseUnit = product.base_unit  # type: ignore[assignment]
    if batch.quantity_mode == "unknown":
        raise _validation(
            "This package has no measured amount to correct; mark it used up or discarded.",
            "target_quantity",
        )
    current = batch.quantity_remaining or ZERO
    if req.remaining_fraction is not None:
        target = (current * Decimal(req.remaining_fraction)).quantize(
            SCALE, rounding=ROUND_HALF_EVEN
        )
        if target <= ZERO:
            raise _validation(
                "Too little would remain to record; mark it used up instead.", "remaining_fraction"
            )
    else:
        assert req.target_quantity is not None
        assert req.unit is not None
        target = (
            ZERO
            if Decimal(req.target_quantity) == 0
            else _convert(req.target_quantity, req.unit, base, "target_quantity")
        )
    if target == current and req.quantity_estimated in (None, batch.quantity_estimated):
        raise _validation("That's already the recorded amount.", "target_quantity")

    batch.quantity_remaining = target
    if target == ZERO:
        batch.status = "closed"
    if req.quantity_estimated is not None:
        batch.quantity_estimated = req.quantity_estimated
    batch.version += 1
    event = _event(
        actor, batch, "correct", base, previous=current, resulting=target, reason=req.reason
    )
    db.add(event)
    db.flush()
    return batch, event


# ---- metadata ----------------------------------------------------------------------------


def update_metadata(
    db: Session, actor: Actor, batch_id: uuid.UUID, req: BatchUpdate
) -> InventoryBatch:
    batch, _ = lock_batch(db, actor.household.id, batch_id)
    _check_version(batch, req.expected_version)
    _check_active(batch)
    changes = req.model_dump(exclude_unset=True, exclude={"expected_version"})
    if "quantity_estimated" in changes:
        if changes["quantity_estimated"] is None:
            del changes["quantity_estimated"]
        elif batch.quantity_mode == "unknown" and changes["quantity_estimated"]:
            raise _validation("Unknown-quantity packages can't be estimates.", "quantity_estimated")
    if not changes:
        raise _validation("Nothing to change.")
    for field, value in changes.items():
        setattr(batch, field, value)
    batch.version += 1
    db.flush()
    return batch


# ---- queries -----------------------------------------------------------------------------


def product_has_history(db: Session, household_id: uuid.UUID, product_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    InventoryBatch.household_id == household_id,
                    InventoryBatch.product_id == product_id,
                )
            )
        )
    )


def has_active_stock(
    db: Session,
    household_id: uuid.UUID,
    *,
    product_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
) -> bool:
    stmt = exists().where(
        InventoryBatch.household_id == household_id, InventoryBatch.status == "active"
    )
    if product_id is not None:
        stmt = stmt.where(InventoryBatch.product_id == product_id)
    if location_id is not None:
        stmt = stmt.where(InventoryBatch.location_id == location_id)
    return bool(db.scalar(select(stmt)))


def fefo_key(batch: InventoryBatch) -> tuple[int, date, datetime, str]:
    """Earliest known expiry first, then oldest acquisition, then stable ID (spec §3.4)."""
    acquired = batch.purchased_at or batch.created_at
    return (
        0 if batch.expires_on is not None else 1,
        batch.expires_on or date.max,
        acquired,
        str(batch.id),
    )


def active_batches(
    db: Session, household_id: uuid.UUID, product_ids: Sequence[uuid.UUID] | None = None
) -> list[InventoryBatch]:
    stmt = select(InventoryBatch).where(
        InventoryBatch.household_id == household_id, InventoryBatch.status == "active"
    )
    if product_ids is not None:
        stmt = stmt.where(InventoryBatch.product_id.in_(product_ids))
    return sorted(db.scalars(stmt).all(), key=fefo_key)
