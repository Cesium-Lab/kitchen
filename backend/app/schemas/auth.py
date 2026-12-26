from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import StrictModel


class LoginRequest(StrictModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class UserOut(BaseModel):
    id: uuid.UUID
    display_name: str
    login_email: str | None


class Membership(BaseModel):
    household_id: uuid.UUID
    household_name: str
    role: Literal["owner", "member"]


class MeResponse(BaseModel):
    user: UserOut
    memberships: list[Membership]
    csrf_token: str = Field(description="Send as X-CSRF-Token on unsafe requests.")
