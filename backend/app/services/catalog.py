"""Household catalog operations: locations, categories and products.

Every query is constrained by ``household_id`` before anything else, so IDs from another
household behave exactly like IDs that do not exist (404).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from psycopg import errors as pg_errors
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import after_cursor, encode_cursor
from app.errors import ApiError, ErrorCode, not_found
from app.models import Category, Location, Product
from app.schemas.catalog import (
    CategoryCreate,
    CategoryUpdate,
    LocationCreate,
    LocationUpdate,
    ProductCreate,
    ProductUpdate,
)

_UNIQUE_MESSAGES: dict[str, tuple[str, str]] = {
    "uq_locations_household_name": ("name", "A location with this name already exists."),
    "uq_categories_household_name": ("name", "A category with this name already exists."),
    "uq_products_household_barcode": ("barcode", "A product with this barcode already exists."),
}


def flush_or_conflict(db: Session) -> None:
    """Flush, translating known unique-index violations into 409 ALREADY_EXISTS."""
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        orig = exc.orig
        if isinstance(orig, pg_errors.UniqueViolation) and orig.diag.constraint_name:
            field, message = _UNIQUE_MESSAGES.get(
                orig.diag.constraint_name, ("", "This record already exists.")
            )
            raise ApiError(409, ErrorCode.ALREADY_EXISTS, message, {"field": field}) from exc
        raise


def paginate[NamedEntity: (Location, Category, Product)](
    db: Session,
    stmt: Select[NamedEntity],
    model: type[NamedEntity],
    limit: int,
    cursor: str | None,
) -> tuple[Sequence[NamedEntity], str | None]:
    sort = func.lower(model.name)
    if cursor:
        stmt = stmt.where(after_cursor(sort, model.id, cursor))
    # The cursor carries PostgreSQL's lower(name), not Python's str.lower(): the two
    # can differ for non-ASCII text, which would skip or repeat rows across pages.
    rows = db.execute(stmt.add_columns(sort).order_by(sort, model.id).limit(limit + 1)).all()
    entities = [row[0] for row in rows]
    if len(rows) <= limit:
        return entities, None
    return entities[:limit], encode_cursor(rows[limit - 1][1], entities[limit - 1].id)


def _get[NamedEntity: (Location, Category, Product)](
    db: Session, model: type[NamedEntity], household_id: uuid.UUID, entity_id: uuid.UUID, label: str
) -> NamedEntity:
    entity = db.scalar(
        select(model).where(model.household_id == household_id, model.id == entity_id)
    )
    if entity is None:
        raise not_found(label)
    return entity


def _apply(entity: object, changes: dict[str, Any]) -> None:
    for field, value in changes.items():
        setattr(entity, field, value)


# ---- locations & categories --------------------------------------------------------


def list_named[Archivable: (Location, Category)](
    db: Session,
    model: type[Archivable],
    household_id: uuid.UUID,
    *,
    include_archived: bool,
    limit: int,
    cursor: str | None,
) -> tuple[Sequence[Archivable], str | None]:
    stmt = select(model).where(model.household_id == household_id)
    if not include_archived:
        stmt = stmt.where(model.archived_at.is_(None))
    return paginate(db, stmt, model, limit, cursor)


def create_location(db: Session, household_id: uuid.UUID, data: LocationCreate) -> Location:
    location = Location(household_id=household_id, name=data.name, kind=data.kind)
    db.add(location)
    flush_or_conflict(db)
    return location


def create_category(db: Session, household_id: uuid.UUID, data: CategoryCreate) -> Category:
    category = Category(household_id=household_id, name=data.name)
    db.add(category)
    flush_or_conflict(db)
    return category


def get_location(db: Session, household_id: uuid.UUID, location_id: uuid.UUID) -> Location:
    return _get(db, Location, household_id, location_id, "Location")


def get_category(db: Session, household_id: uuid.UUID, category_id: uuid.UUID) -> Category:
    return _get(db, Category, household_id, category_id, "Category")


def update_location(
    db: Session, household_id: uuid.UUID, location_id: uuid.UUID, data: LocationUpdate
) -> Location:
    location = get_location(db, household_id, location_id)
    _apply(location, data.model_dump(exclude_unset=True, exclude_none=True))
    flush_or_conflict(db)
    return location


def update_category(
    db: Session, household_id: uuid.UUID, category_id: uuid.UUID, data: CategoryUpdate
) -> Category:
    category = get_category(db, household_id, category_id)
    _apply(category, data.model_dump(exclude_unset=True, exclude_none=True))
    flush_or_conflict(db)
    return category


def archive(entity: Location | Category, now: datetime) -> None:
    """Soft-archive; idempotent. References from products are preserved.
    Checkpoint 2 adds the 'reject while active batches exist' rule for locations."""
    if entity.archived_at is None:
        entity.archived_at = now


# ---- products ---------------------------------------------------------------------


def _require_usable[Archivable: (Location, Category)](
    db: Session, model: type[Archivable], household_id: uuid.UUID, entity_id: uuid.UUID, field: str
) -> None:
    entity = db.scalar(
        select(model).where(model.household_id == household_id, model.id == entity_id)
    )
    if entity is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"{model.__name__} not found.", {"field": field})
    if entity.archived_at is not None:
        raise ApiError(
            422, ErrorCode.VALIDATION_ERROR, f"{model.__name__} is archived.", {"field": field}
        )


def _check_references(db: Session, household_id: uuid.UUID, changes: dict[str, Any]) -> None:
    if changes.get("category_id") is not None:
        _require_usable(db, Category, household_id, changes["category_id"], "category_id")
    if changes.get("default_location_id") is not None:
        _require_usable(
            db, Location, household_id, changes["default_location_id"], "default_location_id"
        )


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_products(
    db: Session,
    household_id: uuid.UUID,
    *,
    search: str | None,
    barcode: str | None,
    category_id: uuid.UUID | None,
    include_archived: bool,
    limit: int,
    cursor: str | None,
) -> tuple[Sequence[Product], str | None]:
    stmt = select(Product).where(Product.household_id == household_id)
    if not include_archived:
        stmt = stmt.where(Product.archived_at.is_(None))
    if barcode is not None:
        stmt = stmt.where(Product.barcode == barcode)
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if search:
        pattern = f"%{_escape_like(search.strip())}%"
        stmt = stmt.where(
            or_(Product.name.ilike(pattern, escape="\\"), Product.brand.ilike(pattern, escape="\\"))
        )
    return paginate(db, stmt, Product, limit, cursor)


def get_product(db: Session, household_id: uuid.UUID, product_id: uuid.UUID) -> Product:
    return _get(db, Product, household_id, product_id, "Product")


def create_product(db: Session, household_id: uuid.UUID, data: ProductCreate) -> Product:
    values = data.model_dump()
    _check_references(db, household_id, values)
    product = Product(household_id=household_id, source="manual", **values)
    db.add(product)
    flush_or_conflict(db)
    return product


def update_product(
    db: Session, household_id: uuid.UUID, product_id: uuid.UUID, data: ProductUpdate
) -> Product:
    product = get_product(db, household_id, product_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is None:
        raise ApiError(
            422, ErrorCode.VALIDATION_ERROR, "Product name cannot be empty.", {"field": "name"}
        )
    if "base_unit" in changes and changes["base_unit"] is None:
        raise ApiError(
            422, ErrorCode.VALIDATION_ERROR, "Base unit is required.", {"field": "base_unit"}
        )
    # Checkpoint 2: reject base_unit changes once the product has inventory history.
    _check_references(db, household_id, changes)
    _apply(product, changes)
    flush_or_conflict(db)
    return product


def archive_product(
    db: Session, household_id: uuid.UUID, product_id: uuid.UUID, now: datetime
) -> None:
    product = get_product(db, household_id, product_id)
    # Checkpoint 2: reject while the product has active stock.
    if product.archived_at is None:
        product.archived_at = now


def restore_product(db: Session, household_id: uuid.UUID, product_id: uuid.UUID) -> Product:
    product = get_product(db, household_id, product_id)
    product.archived_at = None
    flush_or_conflict(db)
    return product
