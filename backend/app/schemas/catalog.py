from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    field_validator,
)

from app.schemas.common import (
    Name80,
    Name120,
    Notes,
    OptionalText120,
    OrmModel,
    StrictModel,
    blank_to_none,
)
from app.schemas.quantities import QuantityStr
from app.services.barcodes import normalize_gtin
from app.services.units import InputUnit, canonical

LocationKind = Literal["fridge", "freezer", "pantry", "counter", "other"]
BaseUnit = Literal["each", "g", "ml"]
Barcode = Annotated[str, AfterValidator(normalize_gtin)]
OptionalBrand = Annotated[OptionalText120 | None, AfterValidator(blank_to_none)]
OptionalNotes = Annotated[Notes | None, BeforeValidator(blank_to_none)]
OptionalBarcode = Annotated[Barcode | None, BeforeValidator(blank_to_none)]
PackageLabel = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
OptionalPackageLabel = Annotated[PackageLabel | None, AfterValidator(blank_to_none)]


class LocationCreate(StrictModel):
    name: Name80
    kind: LocationKind


class LocationUpdate(StrictModel):
    name: Name80 | None = None
    kind: LocationKind | None = None


class LocationOut(OrmModel):
    id: uuid.UUID
    name: str
    kind: LocationKind
    archived_at: datetime | None


class LocationPage(BaseModel):
    items: list[LocationOut]
    next_cursor: str | None


class CategoryCreate(StrictModel):
    name: Name80


class CategoryUpdate(StrictModel):
    name: Name80 | None = None


class CategoryOut(OrmModel):
    id: uuid.UUID
    name: str
    archived_at: datetime | None


class CategoryPage(BaseModel):
    items: list[CategoryOut]
    next_cursor: str | None


class ProductCreate(StrictModel):
    name: Name120
    brand: OptionalBrand = None
    barcode: OptionalBarcode = None
    category_id: uuid.UUID | None = None
    base_unit: BaseUnit
    default_location_id: uuid.UUID | None = None
    notes: OptionalNotes = None
    package_quantity: QuantityStr | None = Field(
        default=None, description="Package size, e.g. 500 for a 500 g box (user-entered)."
    )
    package_unit: InputUnit | None = Field(
        default=None, description="Unit of package_quantity; defaults to the base unit."
    )
    package_label: OptionalPackageLabel = None


class ProductUpdate(StrictModel):
    """Omitted fields are unchanged; explicit null clears nullable fields."""

    name: Name120 | None = None
    brand: OptionalBrand = None
    barcode: OptionalBarcode = None
    category_id: uuid.UUID | None = None
    base_unit: BaseUnit | None = None
    default_location_id: uuid.UUID | None = None
    notes: OptionalNotes = None
    package_quantity: QuantityStr | None = Field(
        default=None, description="Package size, e.g. 500 for a 500 g box (user-entered)."
    )
    package_unit: InputUnit | None = Field(
        default=None, description="Unit of package_quantity; defaults to the base unit."
    )
    package_label: OptionalPackageLabel = None


class ProductOut(OrmModel):
    id: uuid.UUID
    name: str
    brand: str | None
    barcode: str | None
    category_id: uuid.UUID | None
    base_unit: BaseUnit
    default_location_id: uuid.UUID | None
    notes: str | None
    package_quantity: str | None
    package_label: str | None
    kind: Literal["ingredient", "leftover"]
    source: Literal["manual", "open_food_facts"]
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_validator("package_quantity", mode="before")
    @classmethod
    def decimal_to_string(cls, value: object) -> object:
        return canonical(value) if isinstance(value, Decimal) else value


class ProductPage(BaseModel):
    items: list[ProductOut]
    next_cursor: str | None
