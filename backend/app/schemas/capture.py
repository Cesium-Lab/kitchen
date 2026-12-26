"""Barcode lookup, scan sessions, leftovers, reminders, food finds and dashboard."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.catalog import ProductOut
from app.schemas.common import Notes, StrictModel
from app.schemas.inventory import BatchOut
from app.schemas.quantities import QuantityStr
from app.schemas.shopping import LowStockItem
from app.services.barcodes import ScanFormat
from app.services.units import InputUnit

RawCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class Candidate(BaseModel):
    name: str
    brand: str | None
    quantity_text: str | None
    source: str
    source_ref: str


LookupStatus = Literal["local", "cached", "provider", "not_found", "disabled", "unavailable"]


class BarcodeLookupOut(BaseModel):
    normalized_barcode: str
    status: LookupStatus = Field(
        description="local: matches a saved product; cached/provider: suggestion from the "
        "external catalogue; not_found; disabled: lookup off; unavailable: provider down."
    )
    product: ProductOut | None
    candidate: Candidate | None


# ---- scan sessions ---------------------------------------------------------------------


class ScanItemAdd(StrictModel):
    code: RawCode
    format: ScanFormat | None = Field(default=None, description="Symbology from the scanner.")


class ScanItemUpdate(StrictModel):
    """Omitted fields are unchanged."""

    product_id: uuid.UUID | None = None
    quantity_mode: Literal["measured", "unknown"] | None = None
    quantity: QuantityStr | None = Field(default=None, description="Per package.")
    unit: InputUnit | None = None
    quantity_estimated: bool | None = None
    expires_on: date | None = None
    location_id: uuid.UUID | None = None
    count: Annotated[int, Field(ge=1, le=50)] | None = None

    @model_validator(mode="after")
    def quantity_with_unit(self) -> Self:
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit go together")
        return self


class ScanItemOut(BaseModel):
    id: uuid.UUID
    raw_code: str | None
    normalized_barcode: str | None
    product: ProductOut | None
    candidate: Candidate | None
    lookup_status: LookupStatus | None
    quantity_mode: Literal["measured", "unknown"]
    quantity: str | None = Field(description="Per package, in the product's base unit.")
    quantity_estimated: bool
    expires_on: date | None
    location_id: uuid.UUID | None
    count: int
    ready: bool = Field(description="Has a product, a location and a valid amount.")


class ScanSessionOut(BaseModel):
    id: uuid.UUID
    status: Literal["open", "committed", "abandoned"]
    items: list[ScanItemOut]
    created_at: datetime
    committed_at: datetime | None


class ScanCommitResponse(BaseModel):
    session: ScanSessionOut
    batches: list[BatchOut]
    event_ids: list[uuid.UUID]


# ---- leftovers and reminders --------------------------------------------------------------


class LeftoverCreate(StrictModel):
    """Quick leftover capture: reuse a leftover product by name, or create one."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    location_id: uuid.UUID
    quantity_mode: Literal["measured", "unknown"] = "unknown"
    quantity: QuantityStr | None = None
    unit: InputUnit | None = None
    expires_on: date | None = None
    remind_on: date | None = None
    notes: Notes | None = None
    recipe_cook_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def check_mode(self) -> Self:
        if self.quantity_mode == "measured" and (self.quantity is None or self.unit is None):
            raise ValueError("a measured leftover needs quantity and unit")
        if self.quantity_mode == "unknown" and (self.quantity is not None or self.unit is not None):
            raise ValueError("an unknown-amount leftover has no quantity or unit")
        return self


class LeftoverResponse(BaseModel):
    product: ProductOut
    batch: BatchOut
    event_id: uuid.UUID


class ReminderOut(BaseModel):
    batch: BatchOut
    product_id: uuid.UUID
    product_name: str
    location_name: str


class RemindersOut(BaseModel):
    today: date
    due_count: int
    due: list[ReminderOut]
    upcoming: list[ReminderOut] = Field(description="Reminders in the next 7 days.")


# ---- food finds ----------------------------------------------------------------------------

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Place = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class FoodFindCreate(StrictModel):
    title: Title
    location_text: Place
    starts_at: datetime
    ends_at: datetime | None = None
    notes: Notes | None = None

    @model_validator(mode="after")
    def ends_after_start(self) -> Self:
        if self.ends_at is not None and self.ends_at < self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class FoodFindUpdate(StrictModel):
    title: Title | None = None
    location_text: Place | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    notes: Notes | None = None
    status: Literal["upcoming", "attended", "dismissed"] | None = None


class FoodFindImageOut(BaseModel):
    id: uuid.UUID
    url: str = Field(description="Same-origin URL; viewable by any signed-in user.")
    width: int
    height: int


class FoodFindOut(BaseModel):
    id: uuid.UUID
    title: str
    location_text: str
    starts_at: datetime
    ends_at: datetime | None
    notes: str | None
    status: Literal["upcoming", "attended", "dismissed"]
    happening_now: bool
    images: list[FoodFindImageOut]
    created_at: datetime


class FoodFindList(BaseModel):
    items: list[FoodFindOut]
    next_cursor: str | None = None


# ---- dashboard -----------------------------------------------------------------------------


class ExpiringItem(BaseModel):
    product_id: uuid.UUID
    product_name: str
    batch: BatchOut


class DashboardOut(BaseModel):
    today: date
    products_in_stock: int
    active_packages: int
    unknown_amount_packages: int
    expiry_counts: dict[str, int] = Field(description="Active packages per expiry bucket.")
    expiring_soon: list[ExpiringItem] = Field(
        description="Up to 8 packages that are past date or within the warning window."
    )
    reminders_due: list[ReminderOut]
    reminders_due_count: int
    food_finds_today: list[FoodFindOut]
    low_stock: list[LowStockItem] = Field(
        description="Up to 8 products below their low-stock threshold, lowest first."
    )
    low_stock_count: int
