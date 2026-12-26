"""Shopping routes: thresholds, lists, items, suggestions, checkout, purchase history."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.api.idempotent import IdempotencyKey
from app.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_offset, encode_offset
from app.api.v1.inventory import _View
from app.auth.dependencies import DbSession, HouseholdCtx
from app.models import Product, ShoppingItem, ShoppingList, StockThreshold, User
from app.schemas.shopping import (
    CheckoutRequest,
    CheckoutResponse,
    ItemCreate,
    ItemUpdate,
    LowStockItem,
    ProductThresholdOut,
    PurchaseLineOut,
    ReceiptOut,
    ReceiptPage,
    ShoppingItemOut,
    ShoppingListCreate,
    ShoppingListOut,
    ShoppingListPage,
    ShoppingListSummary,
    ShoppingListUpdate,
    StockLevel,
    SuggestionList,
    ThresholdList,
    ThresholdOut,
    ThresholdSet,
)
from app.services import shopping
from app.services.shopping import ZERO, Level, LowStock, amount_out
from app.services.units import canonical

router = APIRouter(prefix="/households/{household_id}", tags=["shopping"])


# ---- serialisation -------------------------------------------------------------------------


def _level_out(level: Level, product: Product) -> StockLevel:
    return StockLevel(
        measured_total=canonical(level.measured),
        unit=product.base_unit,
        unknown_package_count=level.unknown_packages,
    )


def _threshold_out(threshold: StockThreshold, product: Product) -> ThresholdOut:
    return ThresholdOut(
        min=amount_out(threshold.min_quantity, product.base_unit, threshold.display_unit, product),
        enabled=threshold.enabled,
        updated_at=threshold.updated_at,
    )


def _product_threshold_out(
    product: Product, threshold: StockThreshold | None, level: Level
) -> ProductThresholdOut:
    return ProductThresholdOut(
        product_id=product.id,
        product_name=product.name,
        threshold=_threshold_out(threshold, product) if threshold else None,
        stock=_level_out(level, product),
        low=shopping.is_low(threshold, level),
    )


def low_stock_out(row: LowStock) -> LowStockItem:
    product, threshold = row.product, row.threshold
    return LowStockItem(
        product_id=product.id,
        product_name=product.name,
        default_location_id=product.default_location_id,
        package_label=product.package_label,
        min=amount_out(threshold.min_quantity, product.base_unit, threshold.display_unit, product),
        stock=_level_out(row.level, product),
        confidence="incomplete" if row.level.unknown_packages else "complete",
        pending=canonical(row.pending.amount),
        on_list=row.pending.on_list,
        suggested=(
            amount_out(row.suggested, product.base_unit, threshold.display_unit, product)
            if row.suggested > 0
            else None
        ),
    )


def _products(
    db: DbSession, household_id: uuid.UUID, ids: set[uuid.UUID]
) -> dict[uuid.UUID, Product]:
    if not ids:
        return {}
    return {
        p.id: p
        for p in db.scalars(
            select(Product).where(Product.household_id == household_id, Product.id.in_(ids))
        )
    }


def items_out(
    db: DbSession, household_id: uuid.UUID, items: list[ShoppingItem]
) -> list[ShoppingItemOut]:
    products = _products(db, household_id, {i.product_id for i in items if i.product_id})
    result: list[ShoppingItemOut] = []
    for item in items:
        product = products.get(item.product_id) if item.product_id else None
        target = purchased = remaining = None
        if item.target_quantity is not None and item.unit and item.display_unit:
            target = amount_out(item.target_quantity, item.unit, item.display_unit, product)
            bought = item.purchased_quantity or ZERO
            if item.purchased_quantity is not None:
                purchased = amount_out(bought, item.unit, item.display_unit, product)
            left = item.target_quantity - bought
            if left > 0:
                remaining = amount_out(left, item.unit, item.display_unit, product)
        result.append(
            ShoppingItemOut(
                id=item.id,
                list_id=item.list_id,
                product_id=item.product_id,
                product_name=product.name if product else None,
                label=item.label,
                target=target,
                purchased=purchased,
                remaining=remaining,
                status=item.status,
                notes=item.notes,
                version=item.version,
                created_at=item.created_at,
                updated_at=item.updated_at,
                purchased_at=item.purchased_at,
            )
        )
    return result


def _list_out(
    db: DbSession, household_id: uuid.UUID, shopping_list: ShoppingList
) -> ShoppingListOut:
    active, recent = shopping.list_items(db, household_id, shopping_list.id)
    return ShoppingListOut(
        id=shopping_list.id,
        name=shopping_list.name,
        status=shopping_list.status,
        items=items_out(db, household_id, active),
        recently_purchased=items_out(db, household_id, recent),
        created_at=shopping_list.created_at,
        updated_at=shopping_list.updated_at,
    )


def _summary(
    shopping_list: ShoppingList, open_count: int, checked_count: int
) -> ShoppingListSummary:
    return ShoppingListSummary(
        id=shopping_list.id,
        name=shopping_list.name,
        status=shopping_list.status,
        open_count=open_count,
        checked_count=checked_count,
        created_at=shopping_list.created_at,
        updated_at=shopping_list.updated_at,
    )


# ---- thresholds ----------------------------------------------------------------------------


def _threshold_state(
    db: DbSession, household_id: uuid.UUID, product_id: uuid.UUID
) -> ProductThresholdOut:
    product, threshold = shopping.get_threshold(db, household_id, product_id)
    level = shopping.stock_levels(db, household_id, [product.id]).get(product.id, Level(ZERO, 0))
    return _product_threshold_out(product, threshold, level)


@router.get("/products/{product_id}/threshold", response_model=ProductThresholdOut)
def get_threshold(product_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> ProductThresholdOut:
    """The product's low-stock threshold (null when none is set) and its current stock."""
    return _threshold_state(db, ctx.household_id, product_id)


@router.put("/products/{product_id}/threshold", response_model=ProductThresholdOut)
def put_threshold(
    product_id: uuid.UUID, body: ThresholdSet, ctx: HouseholdCtx, db: DbSession
) -> ProductThresholdOut:
    """Set, change or disable (enabled: false) the 'keep at least' amount."""
    shopping.set_threshold(db, ctx.household_id, product_id, body)
    db.commit()
    return _threshold_state(db, ctx.household_id, product_id)


@router.delete(
    "/products/{product_id}/threshold",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_threshold(product_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> Response:
    shopping.delete_threshold(db, ctx.household_id, product_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/thresholds", response_model=ThresholdList)
def list_thresholds(ctx: HouseholdCtx, db: DbSession) -> ThresholdList:
    """Every product with a threshold, by name (for the settings overview)."""
    pairs = shopping.list_thresholds(db, ctx.household_id)
    levels = shopping.stock_levels(db, ctx.household_id, [p.id for p, _ in pairs])
    return ThresholdList(
        items=[_product_threshold_out(p, t, levels.get(p.id, Level(ZERO, 0))) for p, t in pairs]
    )


# ---- lists ---------------------------------------------------------------------------------


@router.get("/shopping-lists", response_model=ShoppingListPage)
def list_shopping_lists(
    ctx: HouseholdCtx, db: DbSession, include_archived: bool = False
) -> ShoppingListPage:
    """Active lists, oldest first (the first one is the household's default list)."""
    rows = shopping.list_lists(db, ctx.household_id, include_archived)
    return ShoppingListPage(items=[_summary(*row) for row in rows], next_cursor=None)


@router.post("/shopping-lists", response_model=ShoppingListOut, status_code=201)
def create_shopping_list(
    body: ShoppingListCreate, ctx: HouseholdCtx, db: DbSession
) -> ShoppingListOut:
    created = shopping.create_list(db, ctx.household_id, ctx.auth.user.id, body)
    db.commit()
    return _list_out(db, ctx.household_id, created)


@router.get("/shopping-lists/{list_id}", response_model=ShoppingListOut)
def get_shopping_list(list_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> ShoppingListOut:
    return _list_out(db, ctx.household_id, shopping.get_list(db, ctx.household_id, list_id))


@router.patch("/shopping-lists/{list_id}", response_model=ShoppingListOut)
def update_shopping_list(
    list_id: uuid.UUID, body: ShoppingListUpdate, ctx: HouseholdCtx, db: DbSession
) -> ShoppingListOut:
    updated = shopping.update_list(db, ctx.household_id, list_id, body)
    db.commit()
    return _list_out(db, ctx.household_id, updated)


@router.delete(
    "/shopping-lists/{list_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def archive_shopping_list(list_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> Response:
    """Archive; items and purchase history are kept."""
    shopping.archive_list(db, ctx.household_id, list_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- items ---------------------------------------------------------------------------------


@router.post("/shopping-lists/{list_id}/items", response_model=ShoppingItemOut, status_code=201)
def add_shopping_item(
    list_id: uuid.UUID, body: ItemCreate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> ShoppingItemOut:
    """Add free text or a product. 409 ALREADY_EXISTS if the product is already listed."""
    view = _View(ctx, request, db)
    item = shopping.add_item(db, view.actor, list_id, body)
    db.commit()
    return items_out(db, ctx.household_id, [item])[0]


@router.patch("/shopping-lists/{list_id}/items/{item_id}", response_model=ShoppingItemOut)
def update_shopping_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ItemUpdate,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
) -> ShoppingItemOut:
    """Edit or tick an open item. Ticking never changes stock; checkout does."""
    view = _View(ctx, request, db)
    item = shopping.update_item(db, view.actor, list_id, item_id, body)
    db.commit()
    return items_out(db, ctx.household_id, [item])[0]


@router.delete(
    "/shopping-lists/{list_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def remove_shopping_item(
    list_id: uuid.UUID, item_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    """Remove an open item; items with purchase history are hidden, not deleted."""
    view = _View(ctx, request, db)
    shopping.remove_item(db, view.actor, list_id, item_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/shopping-lists/{list_id}/suggestions", response_model=SuggestionList)
def get_suggestions(list_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession) -> SuggestionList:
    """Low-stock products still short after what every active list plans to buy (§7.1).
    Never edits a list."""
    shopping.get_list(db, ctx.household_id, list_id)
    rows = shopping.low_stock(db, ctx.household_id)
    return SuggestionList(items=[low_stock_out(r) for r in rows if r.suggested > 0])


@router.post("/shopping-lists/{list_id}/checkout", response_model=CheckoutResponse)
def checkout(
    list_id: uuid.UUID,
    body: CheckoutRequest,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    key: IdempotencyKey,
) -> JSONResponse:
    """Stock bought items and record purchases and item progress atomically."""
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        result = shopping.checkout(db, view.actor, list_id, body)
        return 200, CheckoutResponse(
            receipt_id=result.receipt.id,
            batches=[view.out(b) for b in result.batches],
            event_ids=[e.id for e in result.events],
            items=items_out(db, ctx.household_id, result.items),
        )

    payload = {"list_id": str(list_id), "body": body.model_dump(mode="json")}
    return view.mutate("shopping_checkout", key, payload, action)


# ---- purchase history ----------------------------------------------------------------------


@router.get("/purchases", response_model=ReceiptPage)
def list_purchases(
    ctx: HouseholdCtx, db: DbSession, limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> ReceiptPage:
    """Shopping trips (checkouts), newest first, with their lines."""
    offset = decode_offset(cursor)
    receipts, more = shopping.receipts_page(db, ctx.household_id, offset, limit)
    lines = shopping.receipt_lines(db, ctx.household_id, [r.id for r in receipts])
    names = dict(
        db.execute(
            select(User.id, User.display_name).where(
                User.id.in_({r.actor_user_id for r in receipts})
            )
        ).all()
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
                recorded_total=str(line.recorded_total)
                if line.recorded_total is not None
                else None,
                currency=line.currency,
            )
        )
        if line.recorded_total is not None:
            totals[line.receipt_id] = totals.get(line.receipt_id, ZERO) + line.recorded_total
    items = []
    for receipt in receipts:
        receipt_lines = by_receipt[receipt.id]
        total = totals.get(receipt.id)
        items.append(
            ReceiptOut(
                id=receipt.id,
                merchant=receipt.merchant,
                occurred_at=receipt.occurred_at,
                actor_display_name=names.get(receipt.actor_user_id, ""),
                line_count=len(receipt_lines),
                priced_line_count=sum(1 for ln in receipt_lines if ln.recorded_total is not None),
                recorded_total=f"{total:.2f}" if total is not None else None,
                currency=ctx.household.currency if total is not None else None,
                lines=receipt_lines,
            )
        )
    return ReceiptPage(items=items, next_cursor=encode_offset(offset + limit) if more else None)
