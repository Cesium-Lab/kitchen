from __future__ import annotations

import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.schemas.common import Name80, OrmModel, StrictModel
from app.services.households import validate_timezone

Timezone = Annotated[str, StringConstraints(max_length=64), AfterValidator(validate_timezone)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class HouseholdSummary(BaseModel):
    id: uuid.UUID
    name: str
    role: Literal["owner", "member"]


class HouseholdList(BaseModel):
    items: list[HouseholdSummary]
    next_cursor: str | None = None


class HouseholdOut(OrmModel):
    id: uuid.UUID
    name: str
    timezone: str
    currency: str
    expiry_warning_days: int
    role: Literal["owner", "member"]


class HouseholdUpdate(StrictModel):
    name: Name80 | None = None
    timezone: Timezone | None = None
    currency: Currency | None = None
    expiry_warning_days: int | None = Field(default=None, ge=0, le=60)
