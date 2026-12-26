"""Locations, categories and products, scoped to /households/{household_id}."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.api.pagination import DEFAULT_LIMIT, Cursor, Limit
from app.auth.dependencies import DbSession, HouseholdCtx, app_clock
from app.errors import ApiError, ErrorCode
from app.models import Category, Location
from app.schemas.catalog import (
    CategoryCreate,
    CategoryOut,
    CategoryPage,
    CategoryUpdate,
    LocationCreate,
    LocationOut,
    LocationPage,
    LocationUpdate,
    ProductCreate,
    ProductOut,
    ProductPage,
    ProductUpdate,
)
from app.services import catalog
from app.services.barcodes import normalize_gtin

router = APIRouter(prefix="/households/{household_id}")
IncludeArchived = Annotated[bool, Query()]


# ---- locations -----------------------------------------------------------------------


@router.get("/locations", response_model=LocationPage, tags=["locations"])
def list_locations(
    ctx: HouseholdCtx,
    db: DbSession,
    include_archived: IncludeArchived = False,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> LocationPage:
    rows, next_cursor = catalog.list_named(
        db,
        Location,
        ctx.household_id,
        include_archived=include_archived,
        limit=limit,
        cursor=cursor,
    )
    return LocationPage(
        items=[LocationOut.model_validate(r) for r in rows], next_cursor=next_cursor
    )


@router.post("/locations", response_model=LocationOut, status_code=201, tags=["locations"])
def create_location(body: LocationCreate, ctx: HouseholdCtx, db: DbSession) -> LocationOut:
    location = catalog.create_location(db, ctx.household_id, body)
    db.commit()
    return LocationOut.model_validate(location)


@router.patch("/locations/{location_id}", response_model=LocationOut, tags=["locations"])
def update_location(
    location_id: uuid.UUID, body: LocationUpdate, ctx: HouseholdCtx, db: DbSession
) -> LocationOut:
    location = catalog.update_location(db, ctx.household_id, location_id, body)
    db.commit()
    return LocationOut.model_validate(location)


@router.delete("/locations/{location_id}", status_code=204, tags=["locations"])
def archive_location(
    location_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    catalog.archive(catalog.get_location(db, ctx.household_id, location_id), app_clock(request)())
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- categories ----------------------------------------------------------------------


@router.get("/categories", response_model=CategoryPage, tags=["categories"])
def list_categories(
    ctx: HouseholdCtx,
    db: DbSession,
    include_archived: IncludeArchived = False,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> CategoryPage:
    rows, next_cursor = catalog.list_named(
        db,
        Category,
        ctx.household_id,
        include_archived=include_archived,
        limit=limit,
        cursor=cursor,
    )
    return CategoryPage(
        items=[CategoryOut.model_validate(r) for r in rows], next_cursor=next_cursor
    )


@router.post("/categories", response_model=CategoryOut, status_code=201, tags=["categories"])
def create_category(body: CategoryCreate, ctx: HouseholdCtx, db: DbSession) -> CategoryOut:
    category = catalog.create_category(db, ctx.household_id, body)
    db.commit()
    return CategoryOut.model_validate(category)


@router.patch("/categories/{category_id}", response_model=CategoryOut, tags=["categories"])
def update_category(
    category_id: uuid.UUID, body: CategoryUpdate, ctx: HouseholdCtx, db: DbSession
) -> CategoryOut:
    category = catalog.update_category(db, ctx.household_id, category_id, body)
    db.commit()
    return CategoryOut.model_validate(category)


@router.delete("/categories/{category_id}", status_code=204, tags=["categories"])
def archive_category(
    category_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    catalog.archive(catalog.get_category(db, ctx.household_id, category_id), app_clock(request)())
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- products ------------------------------------------------------------------------


@router.get("/products", response_model=ProductPage, tags=["products"])
def list_products(
    ctx: HouseholdCtx,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=120)] = None,
    barcode: Annotated[str | None, Query(max_length=32)] = None,
    category_id: uuid.UUID | None = None,
    include_archived: IncludeArchived = False,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> ProductPage:
    normalized: str | None = None
    if barcode is not None:
        try:
            normalized = normalize_gtin(barcode)
        except ValueError as exc:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, str(exc), {"field": "barcode"}) from exc
    rows, next_cursor = catalog.list_products(
        db,
        ctx.household_id,
        search=search,
        barcode=normalized,
        category_id=category_id,
        include_archived=include_archived,
        limit=limit,
        cursor=cursor,
    )
    return ProductPage(items=[ProductOut.model_validate(r) for r in rows], next_cursor=next_cursor)


@router.post("/products", response_model=ProductOut, status_code=201, tags=["products"])
def create_product(body: ProductCreate, ctx: HouseholdCtx, db: DbSession) -> ProductOut:
    product = catalog.create_product(db, ctx.household_id, body)
    db.commit()
    return ProductOut.model_validate(product)


@router.get("/products/{product_id}", response_model=ProductOut, tags=["products"])
def get_product(product_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> ProductOut:
    return ProductOut.model_validate(catalog.get_product(db, ctx.household_id, product_id))


@router.patch("/products/{product_id}", response_model=ProductOut, tags=["products"])
def update_product(
    product_id: uuid.UUID, body: ProductUpdate, ctx: HouseholdCtx, db: DbSession
) -> ProductOut:
    product = catalog.update_product(db, ctx.household_id, product_id, body)
    db.commit()
    return ProductOut.model_validate(product)


@router.delete("/products/{product_id}", status_code=204, tags=["products"])
def archive_product(
    product_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    catalog.archive_product(db, ctx.household_id, product_id, app_clock(request)())
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/products/{product_id}/restore", response_model=ProductOut, tags=["products"])
def restore_product(product_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> ProductOut:
    product = catalog.restore_product(db, ctx.household_id, product_id)
    db.commit()
    return ProductOut.model_validate(product)
