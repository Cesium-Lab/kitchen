"""Shopping: thresholds, low-stock suggestions, lists/items and atomic checkout
(spec §3.4, §4.3, §5.2, §7.1).

* Checking an item never touches stock. Only checkout stocks packages, through the
  normal ``inventory.stock_in`` path, in the caller's transaction (all or nothing).
* Item amounts and thresholds are stored in the product's base unit; ``display_unit``
  keeps the unit the user chose (``package`` or an input unit) for display.
* Purchased progress is capped at the target. Over-buying stocks everything but marks
  the item purchased at its target.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode, not_found
from app.models import (
    InventoryBatch,
    Product,
    PurchaseLine,
    PurchaseReceipt,
    ShoppingItem,
    ShoppingList,
    StockEvent,
    StockThreshold,
)
from app.schemas.inventory import StockInRequest
from app.schemas.shopping import (
    Amount,
    CheckoutLine,
    CheckoutRequest,
    ItemCreate,
    ItemUpdate,
    ShoppingListCreate,
    ShoppingListUpdate,
    ThresholdSet,
)
from app.services import inventory
from app.services.inventory import Actor, require_usable
from app.services.units import (
    MAX_QUANTITY,
    SCALE,
    UNITS,
    BaseUnit,
    UnitError,
    canonical,
    parse_quantity,
    to_base,
)

ZERO = Decimal(0)
ACTIVE_ITEM_STATUSES = ("open", "checked")
RECENT_PURCHASED = 20


def _validation(message: str, field: str | None = None) -> ApiError:
    return ApiError(422, ErrorCode.VALIDATION_ERROR, message, {"field": field} if field else None)


# ---- amounts -----------------------------------------------------------------------------


def to_canonical(
    quantity: str, unit: str, product: Product | None, field: str = "quantity"
) -> tuple[Decimal, BaseUnit]:
    """Convert an entered amount to (base amount, base unit). ``package`` needs a
    product with a package size; other units must match the product's dimension."""
    try:
        value = parse_quantity(quantity)
        if unit == "package":
            if product is None or product.package_quantity is None:
                raise UnitError("set a package size on the product to use packages")
            amount = (value * product.package_quantity).quantize(SCALE, rounding=ROUND_HALF_EVEN)
            if amount > MAX_QUANTITY:
                raise UnitError("quantity is too large")
            return amount, product.base_unit  # type: ignore[return-value]  # DB CHECK
        base: BaseUnit = product.base_unit if product is not None else UNITS[unit].base  # type: ignore[assignment]
        return to_base(value, unit, base), base
    except UnitError as exc:
        raise _validation(str(exc), field) from exc


def _trim(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text


def amount_out(quantity: Decimal, unit: str, display_unit: str, product: Product | None) -> Amount:
    """Show a base amount in the unit the user chose (falls back to the base unit)."""
    shown = display_unit
    if display_unit == "package":
        if product is None or product.package_quantity is None:
            shown = unit
            display = quantity
        else:
            display = (quantity / product.package_quantity).quantize(
                SCALE, rounding=ROUND_HALF_EVEN
            )
    else:
        info = UNITS.get(display_unit)
        if info is None or info.base != unit:
            shown = unit
            display = quantity
        else:
            display = (quantity / info.factor).quantize(SCALE, rounding=ROUND_HALF_EVEN)
    return Amount(
        quantity=canonical(quantity),
        unit=unit,
        display_quantity=_trim(display),
        display_unit=shown,
    )


# ---- stock levels ------------------------------------------------------------------------


@dataclass(frozen=True)
class Level:
    measured: Decimal
    unknown_packages: int


def stock_levels(
    db: Session, household_id: uuid.UUID, product_ids: Iterable[uuid.UUID] | None = None
) -> dict[uuid.UUID, Level]:
    stmt = (
        select(
            InventoryBatch.product_id,
            func.coalesce(func.sum(InventoryBatch.quantity_remaining), ZERO),
            func.count().filter(InventoryBatch.quantity_mode == "unknown"),
        )
        .where(InventoryBatch.household_id == household_id, InventoryBatch.status == "active")
        .group_by(InventoryBatch.product_id)
    )
    if product_ids is not None:
        stmt = stmt.where(InventoryBatch.product_id.in_(list(product_ids)))
    return {pid: Level(Decimal(total), int(unknown)) for pid, total, unknown in db.execute(stmt)}


@dataclass(frozen=True)
class Pending:
    amount: Decimal  # compatible remaining amounts on open/checked items
    on_list: bool  # any open/checked item for the product (with or without an amount)
    unquantified: bool  # an item without an amount: treat the product as covered


def pending_by_product(
    db: Session, household_id: uuid.UUID, list_ids: Sequence[uuid.UUID] | None = None
) -> dict[uuid.UUID, Pending]:
    """What active lists still plan to buy, per product (spec §7.1)."""
    stmt = (
        select(ShoppingItem, Product.base_unit)
        .join(
            ShoppingList,
            (ShoppingList.household_id == ShoppingItem.household_id)
            & (ShoppingList.id == ShoppingItem.list_id),
        )
        .join(
            Product,
            (Product.household_id == ShoppingItem.household_id)
            & (Product.id == ShoppingItem.product_id),
        )
        .where(
            ShoppingItem.household_id == household_id,
            ShoppingItem.status.in_(ACTIVE_ITEM_STATUSES),
            ShoppingList.status == "active",
        )
    )
    if list_ids is not None:
        stmt = stmt.where(ShoppingItem.list_id.in_(list(list_ids)))
    result: dict[uuid.UUID, Pending] = {}
    for item, base_unit in db.execute(stmt):
        assert item.product_id is not None
        prev = result.get(item.product_id, Pending(ZERO, False, False))
        amount = prev.amount
        unquantified = prev.unquantified
        if item.target_quantity is None:
            unquantified = True
        elif item.unit == base_unit:  # incompatible amounts never count (spec §7.1)
            amount += item.target_quantity - (item.purchased_quantity or ZERO)
        result[item.product_id] = Pending(amount, True, unquantified)
    return result


# ---- thresholds --------------------------------------------------------------------------


def get_threshold(
    db: Session, household_id: uuid.UUID, product_id: uuid.UUID
) -> tuple[Product, StockThreshold | None]:
    product = db.scalar(
        select(Product).where(Product.household_id == household_id, Product.id == product_id)
    )
    if product is None:
        raise not_found("Product")
    threshold = db.scalar(
        select(StockThreshold).where(
            StockThreshold.household_id == household_id, StockThreshold.product_id == product_id
        )
    )
    return product, threshold


def set_threshold(
    db: Session, household_id: uuid.UUID, product_id: uuid.UUID, req: ThresholdSet
) -> tuple[Product, StockThreshold]:
    product, _ = get_threshold(db, household_id, product_id)
    amount, _ = to_canonical(req.min_quantity, req.unit, product, "min_quantity")
    values = {"min_quantity": amount, "display_unit": req.unit, "enabled": req.enabled}
    db.execute(
        insert(StockThreshold)
        .values(household_id=household_id, product_id=product_id, **values)
        .on_conflict_do_update(
            index_elements=["household_id", "product_id"],
            set_={**values, "updated_at": func.now()},
        )
    )
    db.expire_all()
    _, threshold = get_threshold(db, household_id, product_id)
    assert threshold is not None
    return product, threshold


def delete_threshold(db: Session, household_id: uuid.UUID, product_id: uuid.UUID) -> None:
    get_threshold(db, household_id, product_id)  # 404 for unknown products
    db.execute(
        delete(StockThreshold).where(
            StockThreshold.household_id == household_id, StockThreshold.product_id == product_id
        )
    )


def list_thresholds(db: Session, household_id: uuid.UUID) -> list[tuple[Product, StockThreshold]]:
    rows = db.execute(
        select(Product, StockThreshold)
        .join(
            StockThreshold,
            (StockThreshold.household_id == Product.household_id)
            & (StockThreshold.product_id == Product.id),
        )
        .where(Product.household_id == household_id)
        .order_by(func.lower(Product.name), Product.id)
    ).all()
    return [(p, t) for p, t in rows]


def is_low(threshold: StockThreshold | None, level: Level) -> bool:
    return threshold is not None and threshold.enabled and level.measured < threshold.min_quantity


@dataclass(frozen=True)
class LowStock:
    product: Product
    threshold: StockThreshold
    level: Level
    pending: Pending
    suggested: Decimal  # canonical; 0 when nothing more is needed


def low_stock(
    db: Session, household_id: uuid.UUID, list_ids: Sequence[uuid.UUID] | None = None
) -> list[LowStock]:
    """Products whose measured stock is below an enabled threshold, archived excluded,
    lowest stock relative to the threshold first."""
    pairs = [
        (p, t) for p, t in list_thresholds(db, household_id) if t.enabled and p.archived_at is None
    ]
    levels = stock_levels(db, household_id, [p.id for p, _ in pairs])
    pending = pending_by_product(db, household_id, list_ids)
    result: list[LowStock] = []
    for product, threshold in pairs:
        level = levels.get(product.id, Level(ZERO, 0))
        if not is_low(threshold, level):
            continue
        plan = pending.get(product.id, Pending(ZERO, False, False))
        shortfall = threshold.min_quantity - level.measured - plan.amount
        suggested = max(ZERO, shortfall)
        if plan.unquantified:
            suggested = ZERO  # already on a list without an amount: covered
        if suggested > 0 and threshold.display_unit == "package" and product.package_quantity:
            packages = (suggested / product.package_quantity).to_integral_value(ROUND_CEILING)
            suggested = packages * product.package_quantity
        result.append(LowStock(product, threshold, level, plan, suggested))
    result.sort(key=lambda r: (r.level.measured / r.threshold.min_quantity, r.product.name.lower()))
    return result


# ---- lists -------------------------------------------------------------------------------


def get_list(
    db: Session, household_id: uuid.UUID, list_id: uuid.UUID, *, lock: bool = False
) -> ShoppingList:
    stmt = select(ShoppingList).where(
        ShoppingList.household_id == household_id, ShoppingList.id == list_id
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    found = db.scalar(stmt)
    if found is None:
        raise not_found("Shopping list")
    return found


def _require_active(shopping_list: ShoppingList) -> None:
    if shopping_list.status != "active":
        raise ApiError(409, ErrorCode.CONFLICT, "This shopping list is archived.")


def list_lists(
    db: Session, household_id: uuid.UUID, include_archived: bool
) -> list[tuple[ShoppingList, int, int]]:
    stmt = select(ShoppingList).where(ShoppingList.household_id == household_id)
    if not include_archived:
        stmt = stmt.where(ShoppingList.status == "active")
    lists = db.scalars(stmt.order_by(ShoppingList.created_at, ShoppingList.id)).all()
    counts: dict[tuple[uuid.UUID, str], int] = {
        (lid, status): int(n)
        for lid, status, n in db.execute(
            select(ShoppingItem.list_id, ShoppingItem.status, func.count())
            .where(
                ShoppingItem.household_id == household_id,
                ShoppingItem.status.in_(ACTIVE_ITEM_STATUSES),
            )
            .group_by(ShoppingItem.list_id, ShoppingItem.status)
        )
    }
    return [(sl, counts.get((sl.id, "open"), 0), counts.get((sl.id, "checked"), 0)) for sl in lists]


def create_list(
    db: Session, household_id: uuid.UUID, user_id: uuid.UUID, req: ShoppingListCreate
) -> ShoppingList:
    shopping_list = ShoppingList(household_id=household_id, name=req.name, created_by=user_id)
    db.add(shopping_list)
    db.flush()
    return shopping_list


def update_list(
    db: Session, household_id: uuid.UUID, list_id: uuid.UUID, req: ShoppingListUpdate
) -> ShoppingList:
    shopping_list = get_list(db, household_id, list_id, lock=True)
    shopping_list.name = req.name
    db.flush()
    return shopping_list


def archive_list(db: Session, household_id: uuid.UUID, list_id: uuid.UUID) -> None:
    """Archiving keeps every item and its purchase history."""
    shopping_list = get_list(db, household_id, list_id, lock=True)
    shopping_list.status = "archived"
    db.flush()


def list_items(
    db: Session, household_id: uuid.UUID, list_id: uuid.UUID
) -> tuple[list[ShoppingItem], list[ShoppingItem]]:
    base = select(ShoppingItem).where(
        ShoppingItem.household_id == household_id, ShoppingItem.list_id == list_id
    )
    active = db.scalars(
        base.where(ShoppingItem.status.in_(ACTIVE_ITEM_STATUSES)).order_by(
            ShoppingItem.created_at, ShoppingItem.id
        )
    ).all()
    recent = db.scalars(
        base.where(ShoppingItem.status == "purchased")
        .order_by(ShoppingItem.purchased_at.desc(), ShoppingItem.id)
        .limit(RECENT_PURCHASED)
    ).all()
    return list(active), list(recent)


# ---- items -------------------------------------------------------------------------------


def get_item(
    db: Session,
    household_id: uuid.UUID,
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    *,
    lock: bool = False,
) -> ShoppingItem:
    stmt = select(ShoppingItem).where(
        ShoppingItem.household_id == household_id,
        ShoppingItem.list_id == list_id,
        ShoppingItem.id == item_id,
        ShoppingItem.status != "removed",
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    item = db.scalar(stmt)
    if item is None:
        raise not_found("Shopping item")
    return item


def _check_item_version(item: ShoppingItem, expected: int) -> None:
    if item.version != expected:
        raise ApiError(
            409,
            ErrorCode.STALE_ITEM_VERSION,
            "This item changed. Refresh and review before retrying.",
            {"current_version": item.version, "item_id": str(item.id)},
        )


def _require_editable(item: ShoppingItem) -> None:
    if item.status not in ACTIVE_ITEM_STATUSES:
        raise ApiError(
            409,
            ErrorCode.CONFLICT,
            "This item was already bought.",
            {"status": item.status, "item_id": str(item.id)},
        )


def _active_product_item(
    db: Session, household_id: uuid.UUID, list_id: uuid.UUID, product_id: uuid.UUID
) -> ShoppingItem | None:
    return db.scalar(
        select(ShoppingItem).where(
            ShoppingItem.household_id == household_id,
            ShoppingItem.list_id == list_id,
            ShoppingItem.product_id == product_id,
            ShoppingItem.status.in_(ACTIVE_ITEM_STATUSES),
        )
    )


def add_item(db: Session, actor: Actor, list_id: uuid.UUID, req: ItemCreate) -> ShoppingItem:
    hid = actor.household.id
    shopping_list = get_list(db, hid, list_id, lock=True)  # serialises duplicate checks
    _require_active(shopping_list)
    product: Product | None = None
    if req.product_id is not None:
        product = require_usable(db, Product, hid, req.product_id, "product_id")
        assert isinstance(product, Product)
        existing = _active_product_item(db, hid, list_id, product.id)
        if existing is not None:
            raise ApiError(
                409,
                ErrorCode.ALREADY_EXISTS,
                f"{product.name} is already on this list.",
                {"item_id": str(existing.id)},
            )
    item = ShoppingItem(
        id=uuid.uuid4(),
        household_id=hid,
        list_id=list_id,
        product_id=product.id if product else None,
        label=req.label or (product.name if product else ""),
        notes=req.notes,
        status="open",
        version=1,
        created_by=actor.user_id,
    )
    if req.quantity is not None and req.unit is not None:
        item.target_quantity, item.unit = to_canonical(req.quantity, req.unit, product)
        item.display_unit = req.unit
    db.add(item)
    db.flush()
    return item


def _product_or_none(
    db: Session, household_id: uuid.UUID, product_id: uuid.UUID | None
) -> Product | None:
    if product_id is None:
        return None
    return db.scalar(
        select(Product).where(Product.household_id == household_id, Product.id == product_id)
    )


def update_item(
    db: Session, actor: Actor, list_id: uuid.UUID, item_id: uuid.UUID, req: ItemUpdate
) -> ShoppingItem:
    hid = actor.household.id
    shopping_list = get_list(db, hid, list_id, lock=True)
    _require_active(shopping_list)
    item = get_item(db, hid, list_id, item_id, lock=True)
    _check_item_version(item, req.expected_version)
    _require_editable(item)
    fields = req.model_fields_set

    product = _product_or_none(db, hid, item.product_id)
    if "product_id" in fields and req.product_id != item.product_id:
        if req.product_id is None:
            product = None
        else:
            linked = require_usable(db, Product, hid, req.product_id, "product_id")
            assert isinstance(linked, Product)
            existing = _active_product_item(db, hid, list_id, linked.id)
            if existing is not None and existing.id != item.id:
                raise ApiError(
                    409,
                    ErrorCode.ALREADY_EXISTS,
                    f"{linked.name} is already on this list.",
                    {"item_id": str(existing.id)},
                )
            product = linked
        item.product_id = product.id if product else None
        if "label" not in fields and product is not None:
            item.label = product.name

    if "quantity" in fields:
        if req.quantity is None:
            if item.purchased_quantity is not None:
                raise _validation("Part of this item was already bought.", "quantity")
            item.target_quantity = item.unit = item.display_unit = None
        else:
            assert req.unit is not None
            target, unit = to_canonical(req.quantity, req.unit, product)
            if item.purchased_quantity is not None and (
                unit != item.unit or target < item.purchased_quantity
            ):
                raise _validation(
                    "The amount can't be less than what was already bought.", "quantity"
                )
            item.target_quantity, item.unit, item.display_unit = target, unit, req.unit
    elif item.target_quantity is not None:
        # A kept amount must still fit the (possibly new) product.
        if product is not None and item.unit != product.base_unit:
            raise _validation(
                f"The amount is in {item.unit}, but {product.name} is tracked in "
                f"{product.base_unit}. Change the amount too.",
                "quantity",
            )
        if item.display_unit == "package" and (product is None or not product.package_quantity):
            item.display_unit = item.unit

    if "label" in fields and req.label is not None:
        item.label = req.label
    if "notes" in fields:
        item.notes = req.notes
    if req.checked is not None:
        item.status = "checked" if req.checked else "open"
    item.version += 1
    db.flush()
    return item


def remove_item(db: Session, actor: Actor, list_id: uuid.UUID, item_id: uuid.UUID) -> None:
    """Delete an open/checked item; one with purchase history is kept as ``removed``."""
    hid = actor.household.id
    get_list(db, hid, list_id, lock=True)
    item = get_item(db, hid, list_id, item_id, lock=True)
    _require_editable(item)
    has_history = db.scalar(
        select(func.count()).where(
            PurchaseLine.household_id == hid, PurchaseLine.shopping_item_id == item.id
        )
    )
    if has_history:
        item.status = "removed"
        item.version += 1
    else:
        db.delete(item)
    db.flush()


# ---- checkout ----------------------------------------------------------------------------


@dataclass
class CheckoutResult:
    receipt: PurchaseReceipt
    batches: list[InventoryBatch]
    events: list[StockEvent]
    items: list[ShoppingItem]


def _check_currency(actor: Actor, currency: str | None) -> str:
    chosen = currency or actor.household.currency
    if chosen != actor.household.currency:
        raise _validation(
            f"Only the household currency ({actor.household.currency}) is supported.",
            "currency",
        )
    return chosen


def checkout(db: Session, actor: Actor, list_id: uuid.UUID, req: CheckoutRequest) -> CheckoutResult:
    """Stock bought items and record purchases and item progress, all or nothing."""
    hid = actor.household.id
    shopping_list = get_list(db, hid, list_id, lock=True)
    _require_active(shopping_list)

    item_ids = [line.shopping_item_id for line in req.lines]
    if len(set(item_ids)) != len(item_ids):
        raise _validation("Each shopping item can appear only once per checkout.", "lines")
    # Lock items in a stable order so concurrent checkouts can't deadlock.
    locked = {
        item.id: item
        for item in db.scalars(
            select(ShoppingItem)
            .where(
                ShoppingItem.household_id == hid,
                ShoppingItem.list_id == list_id,
                ShoppingItem.id.in_(item_ids),
                ShoppingItem.status != "removed",
            )
            .order_by(ShoppingItem.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    for item_id in item_ids:
        if item_id not in locked:
            raise not_found("Shopping item")

    occurred = req.purchased_at or actor.now
    receipt = PurchaseReceipt(
        id=uuid.uuid4(),
        household_id=hid,
        merchant=req.merchant,
        occurred_at=occurred,
        actor_user_id=actor.user_id,
    )
    db.add(receipt)
    db.flush()

    result = CheckoutResult(receipt, [], [], [])
    for index, line in enumerate(req.lines):
        item = locked[line.shopping_item_id]
        _check_item_version(item, line.expected_version)
        _require_editable(item)
        if line.stock:
            _checkout_stocked(db, actor, receipt, item, line, occurred, index, result)
        else:
            _checkout_untracked(db, actor, receipt, item, line, occurred, index)
        item.version += 1
        result.items.append(item)
    db.flush()
    return result


def _line_error(message: str, index: int, field: str) -> ApiError:
    return ApiError(422, ErrorCode.VALIDATION_ERROR, message, {"field": f"lines[{index}].{field}"})


def _mark_purchased(item: ShoppingItem, occurred: datetime) -> None:
    item.status = "purchased"
    item.purchased_at = occurred


def _checkout_untracked(
    db: Session,
    actor: Actor,
    receipt: PurchaseReceipt,
    item: ShoppingItem,
    line: CheckoutLine,
    occurred: datetime,
    index: int,
) -> None:
    if item.product_id is not None:
        raise _line_error(
            "Items linked to a product are stocked; choose 'stock' for this line.", index, "stock"
        )
    currency = _check_currency(actor, line.currency) if line.purchase_total else None
    db.add(
        PurchaseLine(
            household_id=actor.household.id,
            batch_id=None,
            receipt_id=receipt.id,
            shopping_item_id=item.id,
            label=item.label,
            occurred_at=occurred,
            quantity=item.target_quantity,
            unit=item.unit,
            recorded_total=Decimal(line.purchase_total) if line.purchase_total else None,
            currency=currency,
        )
    )
    if item.target_quantity is not None:
        item.purchased_quantity = item.target_quantity
    _mark_purchased(item, occurred)


def _checkout_stocked(
    db: Session,
    actor: Actor,
    receipt: PurchaseReceipt,
    item: ShoppingItem,
    line: CheckoutLine,
    occurred: datetime,
    index: int,
    result: CheckoutResult,
) -> None:
    hid = actor.household.id
    product_id = line.product_id or item.product_id
    if product_id is None:
        raise _line_error(
            "Choose or create a product to stock this item (or mark it not stocked).",
            index,
            "product_id",
        )
    if item.product_id is not None and product_id != item.product_id:
        raise _line_error(
            "This item is linked to a different product. Change the item first.",
            index,
            "product_id",
        )
    product = require_usable(db, Product, hid, product_id, f"lines[{index}].product_id")
    assert isinstance(product, Product)
    if item.target_quantity is not None and item.unit != product.base_unit:
        if item.product_id is None and line.mark_complete:
            # Explicit resolve: a free-text note's amount can't be compared with this
            # product, so check the item off and drop the incomparable amount.
            item.target_quantity = item.unit = item.display_unit = None
        else:
            raise _line_error(
                f"The list amount is in {item.unit}, but {product.name} is tracked in "
                f"{product.base_unit}. Edit the item's amount first, or mark it done.",
                index,
                "product_id",
            )
    resolving = item.product_id is None
    if resolving:
        item.product_id = product.id  # resolve the free-text item

    request = StockInRequest(
        product_id=product.id,
        location_id=line.location_id,
        quantity_mode=line.quantity_mode,
        quantity=line.quantity,
        unit=line.unit,
        quantity_estimated=line.quantity_estimated,
        package_count=line.package_count,
        purchased_at=occurred,
        expires_on=line.expires_on,
        kind="purchase",
        purchase_total=line.purchase_total,
        purchase_currency=line.currency,
    )
    batches, events = inventory.stock_in(
        db, actor, request, receipt_id=receipt.id, shopping_item_id=item.id
    )
    result.batches.extend(batches)
    result.events.extend(events)

    measured = line.quantity_mode == "measured"
    if item.target_quantity is None or not measured:
        # No measured target (or no measured amount): explicit checkout completes it.
        if item.target_quantity is not None:
            item.purchased_quantity = item.target_quantity
        _mark_purchased(item, occurred)
        return
    bought = sum((b.quantity_remaining or ZERO for b in batches), ZERO)
    progress = min(item.target_quantity, (item.purchased_quantity or ZERO) + bought)
    item.purchased_quantity = progress
    if progress >= item.target_quantity or line.mark_complete:
        _mark_purchased(item, occurred)
        return
    item.status = "open"  # partial purchase: the remainder stays on the list
    if resolving:
        # The item stays on the list linked to this product: keep one item per product.
        other = db.scalar(
            select(ShoppingItem.id).where(
                ShoppingItem.household_id == hid,
                ShoppingItem.list_id == item.list_id,
                ShoppingItem.product_id == product.id,
                ShoppingItem.status.in_(ACTIVE_ITEM_STATUSES),
                ShoppingItem.id != item.id,
            )
        )
        if other is not None:
            raise ApiError(
                409,
                ErrorCode.ALREADY_EXISTS,
                f"{product.name} is already on this list. Mark this item done, or remove "
                "the other one first.",
                {"field": f"lines[{index}].product_id", "item_id": str(other)},
            )


# ---- purchase history --------------------------------------------------------------------


def receipts_page(
    db: Session, household_id: uuid.UUID, offset: int, limit: int
) -> tuple[list[PurchaseReceipt], bool]:
    rows = db.scalars(
        select(PurchaseReceipt)
        .where(PurchaseReceipt.household_id == household_id)
        .order_by(PurchaseReceipt.occurred_at.desc(), PurchaseReceipt.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return list(rows[:limit]), len(rows) > limit


def receipt_lines(
    db: Session, household_id: uuid.UUID, receipt_ids: Sequence[uuid.UUID]
) -> list[tuple[PurchaseLine, uuid.UUID | None, str | None]]:
    """Lines with (product id, product name) via their package, for display."""
    if not receipt_ids:
        return []
    rows = db.execute(
        select(PurchaseLine, Product.id, Product.name)
        .outerjoin(
            InventoryBatch,
            (InventoryBatch.household_id == PurchaseLine.household_id)
            & (InventoryBatch.id == PurchaseLine.batch_id),
        )
        .outerjoin(
            Product,
            (Product.household_id == InventoryBatch.household_id)
            & (Product.id == InventoryBatch.product_id),
        )
        .where(
            PurchaseLine.household_id == household_id,
            PurchaseLine.receipt_id.in_(list(receipt_ids)),
        )
        .order_by(PurchaseLine.created_at, PurchaseLine.id)
    ).all()
    return list(rows)


def product_shopping_refs(db: Session, household_id: uuid.UUID, product_id: uuid.UUID) -> bool:
    """True when a threshold or an open item amount is stored in the product's unit."""
    threshold = db.scalar(
        select(func.count()).where(
            StockThreshold.household_id == household_id, StockThreshold.product_id == product_id
        )
    )
    items = db.scalar(
        select(func.count()).where(
            ShoppingItem.household_id == household_id,
            ShoppingItem.product_id == product_id,
            ShoppingItem.status.in_(ACTIVE_ITEM_STATUSES),
            ShoppingItem.target_quantity.is_not(None),
        )
    )
    return bool(threshold or items)
