"""Inventory request/response models. Quantities and money are decimal strings."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.schemas.catalog import ProductOut
from app.schemas.common import Notes, StrictModel
from app.schemas.quantities import QuantityStr, TargetQuantityStr, _fraction
from app.services.expiry import ExpiryBucket
from app.services.units import InputUnit

MoneyStr = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^\d{1,12}(\.\d{1,2})?$")
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ExpectedVersion = Annotated[int, Field(ge=1, description="Batch version the client last saw.")]


class StockInRequest(StrictModel):
    product_id: uuid.UUID
    location_id: uuid.UUID
    quantity_mode: Literal["measured", "unknown"] = "measured"
    quantity: QuantityStr | None = Field(
        default=None, description="Amount per package (measured mode)."
    )
    unit: InputUnit | None = None
    quantity_estimated: bool = Field(
        default=True, description="Rough estimate (default) vs weighed/counted exactly."
    )
    package_count: int = Field(
        default=1, ge=1, le=50, description="Packages to add; each becomes its own batch."
    )
    purchased_at: datetime | None = None
    expires_on: date | None = None
    opened_at: datetime | None = None
    kind: Literal["purchase", "initial_stock", "adjustment", "leftover"] = "purchase"
    remind_on: date | None = Field(default=None, description="Optional in-app reminder date.")
    purchase_total: MoneyStr | None = Field(
        default=None, description="Total paid for all packages in this request."
    )
    purchase_currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    notes: Notes | None = None

    @model_validator(mode="after")
    def check_mode(self) -> Self:
        if self.quantity_mode == "measured" and (self.quantity is None or self.unit is None):
            raise ValueError("measured stock needs quantity and unit")
        if self.quantity_mode == "unknown" and (self.quantity is not None or self.unit is not None):
            raise ValueError("unknown-quantity stock must not include quantity or unit")
        if self.kind != "purchase" and self.purchase_total is not None:
            raise ValueError("only purchases can have a purchase total")
        if self.purchase_currency is not None and self.purchase_total is None:
            raise ValueError("purchase_currency requires purchase_total")
        return self


class RemoveRequest(StrictModel):
    """Consume (use) or discard (waste). Exactly one of quantity, all_remaining or
    close_unknown (for unknown-quantity packages)."""

    expected_version: ExpectedVersion
    quantity: QuantityStr | None = None
    unit: InputUnit | None = None
    all_remaining: bool = False
    close_unknown: bool = False
    reason: Reason | None = None

    @model_validator(mode="after")
    def one_amount(self) -> Self:
        chosen = sum([self.quantity is not None, self.all_remaining, self.close_unknown])
        if chosen != 1:
            raise ValueError("give exactly one of quantity, all_remaining or close_unknown")
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit go together")
        return self


class MoveRequest(StrictModel):
    expected_version: ExpectedVersion
    destination_location_id: uuid.UUID
    quantity: QuantityStr | None = None
    unit: InputUnit | None = None
    all_remaining: bool = False

    @model_validator(mode="after")
    def one_amount(self) -> Self:
        if (self.quantity is None) == (not self.all_remaining):
            raise ValueError("give either quantity (partial move) or all_remaining")
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit go together")
        return self


class CorrectRequest(StrictModel):
    """Set the remaining amount. Give target_quantity + unit, or remaining_fraction
    (e.g. 0.5 for "about half left", applied to the current amount under lock)."""

    expected_version: ExpectedVersion
    target_quantity: TargetQuantityStr | None = None
    unit: InputUnit | None = None
    remaining_fraction: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, pattern=r"^0?\.\d{1,6}$"),
            AfterValidator(_fraction),
        ]
        | None
    ) = None
    reason: Reason
    quantity_estimated: bool | None = None

    @model_validator(mode="after")
    def one_target(self) -> Self:
        if (self.target_quantity is None) == (self.remaining_fraction is None):
            raise ValueError("give either target_quantity or remaining_fraction")
        if (self.target_quantity is None) != (self.unit is None):
            raise ValueError("target_quantity and unit go together")
        return self


class BatchUpdate(StrictModel):
    """Metadata only. Quantities change through consume/discard/move/correct."""

    expected_version: ExpectedVersion
    expires_on: date | None = None
    opened_at: datetime | None = None
    notes: Notes | None = None
    quantity_estimated: bool | None = None
    remind_on: date | None = Field(default=None, description="Set, snooze or clear (null).")


class BatchOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    location_id: uuid.UUID
    quantity_mode: Literal["measured", "unknown"]
    quantity_remaining: str | None = Field(description="In the product's base unit.")
    unit: Literal["each", "g", "ml"]
    quantity_estimated: bool
    status: Literal["active", "depleted", "discarded", "closed"]
    purchased_at: datetime | None
    expires_on: date | None
    opened_at: datetime | None
    origin_batch_id: uuid.UUID | None
    remind_on: date | None
    version: int
    notes: str | None
    expiry_bucket: ExpiryBucket
    days_until_expiry: int | None
    created_at: datetime
    updated_at: datetime


class StockInResponse(BaseModel):
    batches: list[BatchOut]
    event_ids: list[uuid.UUID]


class BatchActionResponse(BaseModel):
    batch: BatchOut
    event_id: uuid.UUID


class MoveResponse(BaseModel):
    source: BatchOut
    destination: BatchOut
    event_ids: list[uuid.UUID]


class BatchPage(BaseModel):
    items: list[BatchOut]
    next_cursor: str | None


class EventOut(BaseModel):
    id: uuid.UUID
    batch_id: uuid.UUID
    product_id: uuid.UUID
    event_type: Literal[
        "stock_in", "consume", "waste", "correct", "move_in", "move_out", "unknown_close"
    ]
    delta: str | None
    unit: str | None
    previous_quantity: str | None
    resulting_quantity: str | None
    reason: str | None
    related_event_group: uuid.UUID | None
    actor_user_id: uuid.UUID
    actor_display_name: str
    occurred_at: datetime


class EventPage(BaseModel):
    items: list[EventOut]
    next_cursor: str | None


class InventoryRow(BaseModel):
    """One product with its active packages combined (spec §3.3)."""

    product: ProductOut
    measured_total: str | None = Field(description="Sum of measured packages, base unit.")
    unit: Literal["each", "g", "ml"]
    any_estimated: bool
    package_count: int
    unknown_package_count: int
    approx_packages: str | None = Field(
        description="measured_total / package size rounded to 0.25, when a size is set."
    )
    earliest_expiry: date | None
    expiry_bucket: ExpiryBucket
    packages: list[BatchOut] = Field(description="Active packages, earliest expiry first.")


class InventoryPage(BaseModel):
    items: list[InventoryRow]
    next_cursor: str | None
    today: date = Field(description="Household-local date used for expiry buckets.")
