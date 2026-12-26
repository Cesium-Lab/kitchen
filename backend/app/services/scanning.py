"""Barcode resolution and batch scanning sessions (spec §6, A11, A28, A29).

Resolution order: the household's saved products -> lookup cache -> external provider
(only when enabled). Nothing from a session reaches inventory until commit, which runs
the normal stock-in path for every item in one transaction.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode, not_found
from app.integrations.product_lookup import LookupResult, ProductCandidate, ProductLookup
from app.models import (
    InventoryBatch,
    Location,
    Product,
    ProductLookupCache,
    ScanSession,
    ScanSessionItem,
    StockEvent,
)
from app.schemas.capture import ScanItemAdd, ScanItemUpdate
from app.schemas.inventory import StockInRequest
from app.services import inventory
from app.services.barcodes import ScanFormat, normalize_scanned
from app.services.units import UnitError, parse_quantity, to_base

FOUND_TTL = timedelta(days=30)
NOT_FOUND_TTL = timedelta(days=7)


class LookupRateLimiter:
    """Per-household sliding window on outbound provider calls."""

    def __init__(self, per_minute: int) -> None:
        self._limit = per_minute
        self._calls: dict[uuid.UUID, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, household_id: uuid.UUID) -> bool:
        now = time.monotonic()
        with self._lock:
            calls = self._calls.setdefault(household_id, deque())
            while calls and now - calls[0] >= 60:
                calls.popleft()
            if len(calls) >= self._limit:
                return False
            calls.append(now)
            return True


@dataclass(frozen=True)
class Resolution:
    normalized: str
    status: str  # local | cached | provider | not_found | disabled | unavailable
    product: Product | None
    candidate: ProductCandidate | None


def normalize_or_422(raw: str, scan_format: ScanFormat | None) -> str:
    try:
        return normalize_scanned(raw, scan_format)
    except ValueError as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, str(exc), {"field": "code"}) from exc


def _candidate_from(meta: dict[str, object] | None) -> ProductCandidate | None:
    if not meta:
        return None
    return ProductCandidate(
        name=str(meta.get("name", "")),
        brand=meta.get("brand") if isinstance(meta.get("brand"), str) else None,  # type: ignore[arg-type]
        quantity_text=meta.get("quantity_text")
        if isinstance(meta.get("quantity_text"), str)
        else None,  # type: ignore[arg-type]
        source=str(meta.get("source", "")),
        source_ref=str(meta.get("source_ref", "")),
    )


def resolve(
    db: Session,
    household_id: uuid.UUID,
    normalized: str,
    provider: ProductLookup,
    enabled: bool,
    limiter: LookupRateLimiter,
    now: datetime,
) -> Resolution:
    product = db.scalar(
        select(Product).where(Product.household_id == household_id, Product.barcode == normalized)
    )
    if product is not None:
        return Resolution(normalized, "local", product, None)  # no network call at all
    if not enabled:
        return Resolution(normalized, "disabled", None, None)
    cached = db.get(ProductLookupCache, normalized)
    if cached is not None and cached.expires_at > now:
        if cached.status == "found":
            return Resolution(normalized, "cached", None, _candidate_from(cached.metadata_json))
        return Resolution(normalized, "not_found", None, None)
    if not limiter.allow(household_id):
        return Resolution(normalized, "unavailable", None, None)
    result: LookupResult = provider.lookup(normalized)
    if result.status == "unavailable":
        return Resolution(normalized, "unavailable", None, None)  # errors are not cached
    entry = cached or ProductLookupCache(normalized_barcode=normalized)
    entry.source = provider.source
    entry.status = result.status
    entry.metadata_json = result.candidate.as_json() if result.candidate else None
    entry.fetched_at = now
    entry.expires_at = now + (FOUND_TTL if result.status == "found" else NOT_FOUND_TTL)
    db.add(entry)
    db.flush()
    if result.status == "found":
        return Resolution(normalized, "provider", None, result.candidate)
    return Resolution(normalized, "not_found", None, None)


# ---- sessions --------------------------------------------------------------------------


def get_session(
    db: Session, household_id: uuid.UUID, session_id: uuid.UUID, *, lock: bool = False
) -> ScanSession:
    stmt = select(ScanSession).where(
        ScanSession.household_id == household_id, ScanSession.id == session_id
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    session = db.scalar(stmt)
    if session is None:
        raise not_found("Scan session")
    return session


def _require_open(session: ScanSession) -> None:
    if session.status != "open":
        raise ApiError(
            409,
            ErrorCode.CONFLICT,
            f"This scan session is {session.status}.",
            {"status": session.status},
        )


def items(db: Session, session: ScanSession) -> list[ScanSessionItem]:
    return list(
        db.scalars(
            select(ScanSessionItem)
            .where(ScanSessionItem.session_id == session.id)
            .order_by(ScanSessionItem.sort_order)
        ).all()
    )


def _last_stock_in(db: Session, product: Product) -> tuple[Decimal | None, uuid.UUID | None]:
    """Per-package amount and location of this product's most recent stock-in."""
    row = db.execute(
        select(StockEvent.delta, InventoryBatch.location_id)
        .join(InventoryBatch, InventoryBatch.id == StockEvent.batch_id)
        .where(
            StockEvent.household_id == product.household_id,
            StockEvent.product_id == product.id,
            StockEvent.event_type == "stock_in",
        )
        .order_by(StockEvent.occurred_at.desc(), StockEvent.id.desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else (None, None)


def _apply_product_defaults(db: Session, item: ScanSessionItem, product: Product) -> None:
    """Prefill so a repeat scan is one tap: package size, else the user's own last
    stock-in amount (still marked as an estimate), else 1 for counted items; usual
    location, else where it went last time."""
    item.product_id = product.id
    last_amount: Decimal | None = None
    last_location: uuid.UUID | None = None
    if product.package_quantity is None or product.default_location_id is None:
        last_amount, last_location = _last_stock_in(db, product)
    if item.quantity is None and item.quantity_mode == "measured":
        item.quantity = (
            product.package_quantity
            or last_amount
            or (Decimal(1) if product.base_unit == "each" else None)
        )
    if item.location_id is None:
        item.location_id = product.default_location_id or last_location


def add_item(
    db: Session,
    actor: inventory.Actor,
    session_id: uuid.UUID,
    req: ScanItemAdd,
    provider: ProductLookup,
    enabled: bool,
    limiter: LookupRateLimiter,
) -> tuple[ScanSessionItem, str]:
    """Add a scan. Scanning a code already in the tray increments its count."""
    session = get_session(db, actor.household.id, session_id, lock=True)
    _require_open(session)
    normalized = normalize_or_422(req.code, req.format)
    existing = db.scalar(
        select(ScanSessionItem).where(
            ScanSessionItem.session_id == session.id,
            ScanSessionItem.normalized_barcode == normalized,
        )
    )
    if existing is not None:
        existing.count = min(existing.count + 1, 50)
        db.flush()
        status = (
            "local" if existing.product_id else ("cached" if existing.candidate else "not_found")
        )
        return existing, status
    resolution = resolve(db, actor.household.id, normalized, provider, enabled, limiter, actor.now)
    next_order = (
        db.scalar(
            select(func.max(ScanSessionItem.sort_order)).where(
                ScanSessionItem.session_id == session.id
            )
        )
        or 0
    ) + 1
    item = ScanSessionItem(
        household_id=actor.household.id,
        session_id=session.id,
        raw_code=req.code,
        normalized_barcode=normalized,
        candidate=resolution.candidate.as_json() if resolution.candidate else None,
        quantity_mode="measured",
        quantity_estimated=True,
        count=1,
        sort_order=next_order,
    )
    if resolution.product is not None:
        _apply_product_defaults(db, item, resolution.product)
    db.add(item)
    db.flush()
    return item, resolution.status


def _get_item(db: Session, session: ScanSession, item_id: uuid.UUID) -> ScanSessionItem:
    item = db.scalar(
        select(ScanSessionItem).where(
            ScanSessionItem.session_id == session.id, ScanSessionItem.id == item_id
        )
    )
    if item is None:
        raise not_found("Scan item")
    return item


def update_item(
    db: Session,
    actor: inventory.Actor,
    session_id: uuid.UUID,
    item_id: uuid.UUID,
    req: ScanItemUpdate,
) -> ScanSessionItem:
    hid = actor.household.id
    session = get_session(db, hid, session_id, lock=True)
    _require_open(session)
    item = _get_item(db, session, item_id)
    changes = req.model_dump(exclude_unset=True)
    if "product_id" in changes:
        if changes["product_id"] is None:
            item.product_id = None
        else:
            product = db.scalar(
                select(Product).where(
                    Product.household_id == hid, Product.id == changes["product_id"]
                )
            )
            if product is None:
                raise ApiError(
                    404, ErrorCode.NOT_FOUND, "Product not found.", {"field": "product_id"}
                )
            if product.archived_at is not None:
                raise ApiError(
                    422, ErrorCode.VALIDATION_ERROR, "Product is archived.", {"field": "product_id"}
                )
            if item.normalized_barcode and product.barcode not in (None, item.normalized_barcode):
                raise ApiError(
                    409,
                    ErrorCode.CONFLICT,
                    "That product already has a different barcode.",
                    {"field": "product_id"},
                )
            if item.product_id != product.id:
                item.quantity = None  # re-prefill for the new product's unit
            _apply_product_defaults(db, item, product)
    if "location_id" in changes and changes["location_id"] is not None:
        location = db.scalar(
            select(Location).where(
                Location.household_id == hid, Location.id == changes["location_id"]
            )
        )
        if location is None:
            raise ApiError(
                404, ErrorCode.NOT_FOUND, "Location not found.", {"field": "location_id"}
            )
        if location.archived_at is not None:
            raise ApiError(
                422, ErrorCode.VALIDATION_ERROR, "Location is archived.", {"field": "location_id"}
            )
        item.location_id = location.id
    if changes.get("quantity_mode") is not None:
        item.quantity_mode = changes["quantity_mode"]
        if item.quantity_mode == "unknown":
            item.quantity = None
            item.quantity_estimated = False
    if req.quantity is not None and req.unit is not None:
        if item.product_id is None:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "Choose the product before its amount.",
                {"field": "quantity"},
            )
        product = db.get(Product, item.product_id)
        assert product is not None
        try:
            item.quantity = to_base(parse_quantity(req.quantity), req.unit, product.base_unit)  # type: ignore[arg-type]
        except UnitError as exc:
            raise ApiError(
                422, ErrorCode.VALIDATION_ERROR, str(exc), {"field": "quantity"}
            ) from exc
        item.quantity_mode = "measured"
    for field in ("quantity_estimated", "count"):
        if changes.get(field) is not None:
            setattr(item, field, changes[field])
    if "expires_on" in changes:
        item.expires_on = changes["expires_on"]
    db.flush()
    return item


def remove_item(
    db: Session, actor: inventory.Actor, session_id: uuid.UUID, item_id: uuid.UUID
) -> None:
    session = get_session(db, actor.household.id, session_id, lock=True)
    _require_open(session)
    db.delete(_get_item(db, session, item_id))
    db.flush()


def item_ready(item: ScanSessionItem) -> bool:
    if item.product_id is None or item.location_id is None:
        return False
    return item.quantity_mode == "unknown" or (item.quantity is not None and item.quantity > 0)


def commit(
    db: Session, actor: inventory.Actor, session_id: uuid.UUID
) -> tuple[ScanSession, list[InventoryBatch], list[StockEvent]]:
    """Stock every item through the normal stock-in path, all or nothing. Confirmed
    barcode matches are saved on products so the next scan resolves locally."""
    session = get_session(db, actor.household.id, session_id, lock=True)
    _require_open(session)
    rows = items(db, session)
    if not rows:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Scan at least one item first.")
    not_ready = [str(i.id) for i in rows if not item_ready(i)]
    if not_ready:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Some items still need a product, location or amount.",
            {"item_ids": not_ready},
        )
    batches: list[InventoryBatch] = []
    events: list[StockEvent] = []
    for item in rows:
        product = db.scalar(
            select(Product)
            .where(Product.household_id == actor.household.id, Product.id == item.product_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        assert product is not None
        if item.normalized_barcode and product.barcode is None:
            product.barcode = item.normalized_barcode  # save the confirmed match
        measured = item.quantity_mode == "measured"
        request = StockInRequest(
            product_id=product.id,
            location_id=item.location_id,
            quantity_mode=item.quantity_mode,
            quantity=str(item.quantity) if measured else None,
            unit=product.base_unit if measured else None,
            quantity_estimated=item.quantity_estimated if measured else False,
            package_count=item.count,
            expires_on=item.expires_on,
            kind="purchase",
        )
        made, made_events = inventory.stock_in(db, actor, request)
        batches.extend(made)
        events.extend(made_events)
    session.status = "committed"
    session.committed_at = actor.now
    db.flush()
    return session, batches, events


def abandon(db: Session, actor: inventory.Actor, session_id: uuid.UUID) -> ScanSession:
    session = get_session(db, actor.household.id, session_id, lock=True)
    if session.status == "open":
        session.status = "abandoned"
    db.flush()
    return session
