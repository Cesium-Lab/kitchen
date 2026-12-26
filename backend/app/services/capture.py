"""Leftovers, reminders, campus food finds and the dashboard (spec §3.6, A31, A32)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode, not_found
from app.models import (
    FoodFind,
    Household,
    InventoryBatch,
    Location,
    Product,
    RecipeCook,
    StockEvent,
)
from app.schemas.capture import FoodFindCreate, FoodFindUpdate, LeftoverCreate
from app.schemas.inventory import StockInRequest
from app.services import inventory
from app.services.units import UNITS

DEFAULT_FIND_DURATION = timedelta(hours=3)
UPCOMING_REMINDER_DAYS = 7
RECENT_FIND_DAYS = 14


# ---- leftovers ---------------------------------------------------------------------------


def add_leftover(
    db: Session, actor: inventory.Actor, req: LeftoverCreate
) -> tuple[Product, InventoryBatch, StockEvent]:
    """Reuse the household's leftover product with this name (case-insensitive) or create
    one, then stock one package. Leftovers are ordinary inventory."""
    hid = actor.household.id
    # Validate first: a foreign or archived location must be a clean 404/422, not a FK error.
    inventory.require_usable(db, Location, hid, req.location_id, "location_id")
    if req.recipe_cook_id is not None:
        found = db.scalar(
            select(RecipeCook.id).where(
                RecipeCook.household_id == hid, RecipeCook.id == req.recipe_cook_id
            )
        )
        if found is None:
            raise ApiError(
                404, ErrorCode.NOT_FOUND, "Recipe cook not found.", {"field": "recipe_cook_id"}
            )
    base_unit = UNITS[req.unit].base if req.unit else "each"
    product = db.scalar(
        select(Product).where(
            Product.household_id == hid,
            Product.kind == "leftover",
            func.lower(Product.name) == req.name.lower(),
        )
    )
    if product is None:
        product = Product(
            household_id=hid,
            name=req.name,
            base_unit=base_unit,
            kind="leftover",
            default_location_id=req.location_id,
            source="manual",
        )
        db.add(product)
        db.flush()
    elif product.archived_at is not None:
        product.archived_at = None  # reuse the name rather than fail
    if req.quantity_mode == "measured" and UNITS[req.unit or "each"].base != product.base_unit:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            f"Earlier '{product.name}' leftovers were tracked in {product.base_unit}; "
            "use a matching unit.",
            {"field": "unit"},
        )
    batches, events = inventory.stock_in(
        db,
        actor,
        StockInRequest(
            product_id=product.id,
            location_id=req.location_id,
            quantity_mode=req.quantity_mode,
            quantity=req.quantity,
            unit=req.unit,
            quantity_estimated=True,
            expires_on=req.expires_on,
            remind_on=req.remind_on,
            kind="leftover",
            notes=req.notes,
        ),
    )
    batches[0].recipe_cook_id = req.recipe_cook_id  # leftover of a recorded cook (§3.6)
    db.flush()
    return product, batches[0], events[0]


# ---- reminders ---------------------------------------------------------------------------


def reminders(
    db: Session, household_id: uuid.UUID, today: date
) -> tuple[
    list[tuple[InventoryBatch, Product, Location]], list[tuple[InventoryBatch, Product, Location]]
]:
    """(due, upcoming). Only active packages count: using or discarding clears them."""
    rows = db.execute(
        select(InventoryBatch, Product, Location)
        .join(
            Product,
            (Product.id == InventoryBatch.product_id)
            & (Product.household_id == InventoryBatch.household_id),
        )
        .join(
            Location,
            (Location.id == InventoryBatch.location_id)
            & (Location.household_id == InventoryBatch.household_id),
        )
        .where(
            InventoryBatch.household_id == household_id,
            InventoryBatch.status == "active",
            InventoryBatch.remind_on.is_not(None),
            InventoryBatch.remind_on <= today + timedelta(days=UPCOMING_REMINDER_DAYS),
        )
        .order_by(InventoryBatch.remind_on, Product.name, InventoryBatch.id)
    ).all()
    due = [(b, p, loc) for b, p, loc in rows if b.remind_on is not None and b.remind_on <= today]
    upcoming = [
        (b, p, loc) for b, p, loc in rows if b.remind_on is not None and b.remind_on > today
    ]
    return due, upcoming


def due_reminder_count(db: Session, household_id: uuid.UUID, today: date) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(InventoryBatch)
            .where(
                InventoryBatch.household_id == household_id,
                InventoryBatch.status == "active",
                InventoryBatch.remind_on <= today,
            )
        )
        or 0
    )


# ---- food finds --------------------------------------------------------------------------


def find_end(find: FoodFind) -> datetime:
    return find.ends_at or find.starts_at + DEFAULT_FIND_DURATION


def happening_now(find: FoodFind, now: datetime) -> bool:
    return find.status == "upcoming" and find.starts_at <= now <= find_end(find)


def create_find(db: Session, actor: inventory.Actor, req: FoodFindCreate) -> FoodFind:
    find = FoodFind(
        household_id=actor.household.id,
        title=req.title,
        location_text=req.location_text,
        starts_at=req.starts_at,
        ends_at=req.ends_at,
        notes=req.notes,
        status="upcoming",
        created_by=actor.user_id,
    )
    db.add(find)
    db.flush()
    return find


def get_find(db: Session, household_id: uuid.UUID, find_id: uuid.UUID) -> FoodFind:
    find = db.scalar(
        select(FoodFind).where(FoodFind.household_id == household_id, FoodFind.id == find_id)
    )
    if find is None:
        raise not_found("Food find")
    return find


def update_find(
    db: Session, household_id: uuid.UUID, find_id: uuid.UUID, req: FoodFindUpdate
) -> FoodFind:
    find = get_find(db, household_id, find_id)
    for field, value in req.model_dump(exclude_unset=True).items():
        if field in {"title", "location_text", "starts_at", "status"} and value is None:
            raise ApiError(
                422, ErrorCode.VALIDATION_ERROR, f"{field} cannot be empty.", {"field": field}
            )
        setattr(find, field, value)
    if find.ends_at is not None and find.ends_at < find.starts_at:
        raise ApiError(
            422, ErrorCode.VALIDATION_ERROR, "ends_at must be after starts_at", {"field": "ends_at"}
        )
    db.flush()
    return find


def archive_find(db: Session, household_id: uuid.UUID, find_id: uuid.UUID, now: datetime) -> None:
    find = get_find(db, household_id, find_id)
    if find.archived_at is None:
        find.archived_at = now


def list_finds(db: Session, household_id: uuid.UUID, scope: str, now: datetime) -> list[FoodFind]:
    """upcoming: not archived/dismissed/attended and not yet over (soonest first).
    recent: everything else from the last 14 days (newest first)."""
    base = select(FoodFind).where(
        FoodFind.household_id == household_id, FoodFind.archived_at.is_(None)
    )
    # COALESCE rather than "ends_at >= now OR ...": with a NULL end time that expression
    # is NULL, and NOT NULL is still NULL, so finished finds would vanish from "recent".
    effective_end = func.coalesce(FoodFind.ends_at, FoodFind.starts_at + DEFAULT_FIND_DURATION)
    ongoing = effective_end >= now
    if scope == "upcoming":
        stmt = base.where(FoodFind.status == "upcoming", ongoing).order_by(
            FoodFind.starts_at, FoodFind.id
        )
    else:
        stmt = (
            base.where(FoodFind.starts_at >= now - timedelta(days=RECENT_FIND_DAYS))
            .where(~(ongoing & (FoodFind.status == "upcoming")))
            .order_by(FoodFind.starts_at.desc(), FoodFind.id)
        )
    return list(db.scalars(stmt.limit(100)).all())


def finds_today(db: Session, household: Household, now: datetime) -> list[FoodFind]:
    """Upcoming finds happening now or later today in the household's time zone."""
    tz = ZoneInfo(household.timezone)
    local_now = now.astimezone(tz)
    end_of_day = datetime.combine(local_now.date() + timedelta(days=1), time.min, tz)
    return [f for f in list_finds(db, household.id, "upcoming", now) if f.starts_at < end_of_day]
