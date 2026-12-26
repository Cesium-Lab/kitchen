"""Shopping request/response models (spec §5.1, §5.2, §7.1). Decimal strings only.

Amounts are entered as ``quantity`` + ``unit``, where ``unit`` is an input unit
(``each``, ``g``, ``lb``, ``cup``...) or ``package`` for products with a package size.
Responses give the canonical amount in the base unit (``each``/``g``/``ml``) plus the
same amount in the unit it was entered in (``display_quantity`` / ``display_unit``).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from app.schemas.catalog import OptionalNotes
from app.schemas.common import Name80, Name120, StrictModel, blank_to_none
from app.schemas.inventory import BatchOut, MoneyStr
from app.schemas.quantities import QuantityStr
from app.services.units import InputUnit

AmountUnit = Literal[
    "package", "each", "g", "kg", "mg", "oz", "lb", "ml", "l", "cup", "tbsp", "tsp"
]
BaseUnit = Literal["each", "g", "ml"]
ItemStatus = Literal["open", "checked", "purchased"]
StockConfidence = Literal["complete", "incomplete"]
Merchant = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None,
    BeforeValidator(blank_to_none),
]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class Amount(BaseModel):
    """An amount in the base unit and in the unit the user chose."""

    quantity: str = Field(description="Canonical amount in `unit`.")
    unit: BaseUnit
    display_quantity: str = Field(description="Same amount in `display_unit`, trimmed.")
    display_unit: AmountUnit


# ---- thresholds ------------------------------------------------------------------------


class ThresholdSet(StrictModel):
    min_quantity: QuantityStr = Field(description='"Keep at least" amount.')
    unit: AmountUnit
    enabled: bool = True


class ThresholdOut(BaseModel):
    min: Amount
    enabled: bool
    updated_at: datetime


class StockLevel(BaseModel):
    measured_total: str = Field(description="Sum of active measured packages, base unit.")
    unit: BaseUnit
    unknown_package_count: int = Field(
        description="Packages with unknown amounts: the real stock may be higher."
    )


class ProductThresholdOut(BaseModel):
    product_id: uuid.UUID
    product_name: str
    threshold: ThresholdOut | None
    stock: StockLevel
    low: bool = Field(description="Enabled threshold and measured stock below it.")


class ThresholdList(BaseModel):
    items: list[ProductThresholdOut]


# ---- lists and items ---------------------------------------------------------------------


class ShoppingListCreate(StrictModel):
    name: Name80


class ShoppingListUpdate(StrictModel):
    name: Name80


class ShoppingListSummary(BaseModel):
    id: uuid.UUID
    name: str
    status: Literal["active", "archived"]
    open_count: int
    checked_count: int
    created_at: datetime
    updated_at: datetime


class ShoppingListPage(BaseModel):
    items: list[ShoppingListSummary]
    next_cursor: str | None


class ItemCreate(StrictModel):
    """Free text (label) or a product (label defaults to its name), optional amount."""

    label: Name120 | None = None
    product_id: uuid.UUID | None = None
    quantity: QuantityStr | None = None
    unit: AmountUnit | None = None
    notes: OptionalNotes = None

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.label is None and self.product_id is None:
            raise ValueError("give a label or a product_id")
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit go together")
        return self


class ItemUpdate(StrictModel):
    """Omitted fields are unchanged. ``checked`` ticks or unticks the item (never stock).
    ``product_id: null`` unlinks the product; ``quantity: null`` clears the amount."""

    expected_version: int = Field(ge=1)
    label: Name120 | None = None
    product_id: uuid.UUID | None = None
    quantity: QuantityStr | None = None
    unit: AmountUnit | None = None
    notes: OptionalNotes = None
    checked: bool | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        if ("quantity" in self.model_fields_set) != ("unit" in self.model_fields_set):
            raise ValueError("quantity and unit go together")
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit go together")
        return self


class ShoppingItemOut(BaseModel):
    id: uuid.UUID
    list_id: uuid.UUID
    product_id: uuid.UUID | None
    product_name: str | None
    label: str
    target: Amount | None
    purchased: Amount | None = Field(description="Bought so far (capped at the target).")
    remaining: Amount | None = Field(description="Target minus bought, when there is a target.")
    status: ItemStatus
    notes: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    purchased_at: datetime | None


class ShoppingListOut(BaseModel):
    id: uuid.UUID
    name: str
    status: Literal["active", "archived"]
    items: list[ShoppingItemOut] = Field(description="Open and checked items, oldest first.")
    recently_purchased: list[ShoppingItemOut] = Field(
        description="Up to 20 purchased items, newest first."
    )
    created_at: datetime
    updated_at: datetime


# ---- suggestions and low stock -----------------------------------------------------------


class LowStockItem(BaseModel):
    product_id: uuid.UUID
    product_name: str
    default_location_id: uuid.UUID | None
    package_label: str | None
    min: Amount
    stock: StockLevel
    confidence: StockConfidence = Field(
        description="incomplete when unknown-amount packages could cover the shortfall."
    )
    pending: str = Field(description="Still to buy on open/checked items of active lists.")
    on_list: bool = Field(description="An open or checked item for this product exists.")
    suggested: Amount | None = Field(
        description="max(0, min - stock - pending), rounded up to whole packages when the "
        "threshold is in packages. Null when nothing more is needed."
    )


class SuggestionList(BaseModel):
    items: list[LowStockItem]


# ---- checkout ----------------------------------------------------------------------------


class CheckoutLine(StrictModel):
    """One shopping item bought. ``stock: false`` records an untracked purchase (e.g.
    paper towels): allowed only for items without a product, and creates no inventory."""

    shopping_item_id: uuid.UUID
    expected_version: int = Field(ge=1)
    stock: bool = True
    product_id: uuid.UUID | None = Field(
        default=None, description="Defaults to the item's product; links a free-text item."
    )
    location_id: uuid.UUID | None = None
    quantity_mode: Literal["measured", "unknown"] = "measured"
    quantity: QuantityStr | None = Field(default=None, description="Amount per package.")
    unit: InputUnit | None = None
    quantity_estimated: bool = False
    package_count: int = Field(default=1, ge=1, le=50)
    expires_on: date | None = None
    purchase_total: MoneyStr | None = Field(
        default=None, description="Total paid for this line (all packages)."
    )
    currency: Currency | None = None
    mark_complete: bool = Field(
        default=False, description="Mark purchased even if less than the target was bought."
    )

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.currency is not None and self.purchase_total is None:
            raise ValueError("currency requires purchase_total")
        if not self.stock:
            return self
        if self.location_id is None:
            raise ValueError("stocked lines need a location_id")
        if self.quantity_mode == "measured" and (self.quantity is None or self.unit is None):
            raise ValueError("measured lines need quantity and unit")
        if self.quantity_mode == "unknown" and (self.quantity is not None or self.unit is not None):
            raise ValueError("unknown-quantity lines must not include quantity or unit")
        return self


class CheckoutRequest(StrictModel):
    merchant: Merchant = None
    purchased_at: datetime | None = None
    lines: list[CheckoutLine] = Field(min_length=1, max_length=100)


class CheckoutResponse(BaseModel):
    receipt_id: uuid.UUID
    batches: list[BatchOut]
    event_ids: list[uuid.UUID]
    items: list[ShoppingItemOut]


# ---- purchase history --------------------------------------------------------------------


class PurchaseLineOut(BaseModel):
    id: uuid.UUID
    label: str = Field(description="Product name, or the item label for untracked lines.")
    product_id: uuid.UUID | None
    batch_id: uuid.UUID | None
    shopping_item_id: uuid.UUID | None
    stocked: bool
    quantity: str | None
    unit: BaseUnit | None
    recorded_total: str | None
    currency: str | None


class ReceiptImageOut(BaseModel):
    id: uuid.UUID
    url: str = Field(description="Household members only.")
    width: int
    height: int
    created_at: datetime


class ReceiptUpdate(StrictModel):
    """Edit a trip afterwards. Omitted fields are unchanged; ``merchant: null`` clears it.
    Changing the date moves the trip's purchase lines with it (recorded spending)."""

    merchant: Merchant = None
    occurred_at: datetime | None = None


class ReceiptOut(BaseModel):
    id: uuid.UUID
    merchant: str | None
    occurred_at: datetime
    updated_at: datetime
    actor_display_name: str
    line_count: int
    priced_line_count: int
    recorded_total: str | None = Field(
        description="Sum of recorded prices (recorded spend, not necessarily the full bill)."
    )
    currency: str | None
    lines: list[PurchaseLineOut]
    images: list[ReceiptImageOut]


class ReceiptPage(BaseModel):
    items: list[ReceiptOut]
    next_cursor: str | None
