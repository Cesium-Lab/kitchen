"""Household membership listing and settings (spec §5.1)."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.auth.dependencies import CurrentAuth, DbSession, HouseholdCtx, OwnerCtx
from app.models import Household, HouseholdMember
from app.schemas.households import HouseholdList, HouseholdOut, HouseholdSummary, HouseholdUpdate

router = APIRouter(tags=["households"])


def household_out(household: Household, role: str) -> HouseholdOut:
    return HouseholdOut(
        id=household.id,
        name=household.name,
        timezone=household.timezone,
        currency=household.currency,
        expiry_warning_days=household.expiry_warning_days,
        role=role,
    )


@router.get("/households", response_model=HouseholdList)
def list_households(auth: CurrentAuth, db: DbSession) -> HouseholdList:
    rows = db.execute(
        select(Household.id, Household.name, HouseholdMember.role)
        .join(HouseholdMember, HouseholdMember.household_id == Household.id)
        .where(HouseholdMember.user_id == auth.user.id)
        .order_by(Household.name, Household.id)
    ).all()
    return HouseholdList(
        items=[HouseholdSummary(id=hid, name=name, role=role) for hid, name, role in rows]
    )


@router.get("/households/{household_id}", response_model=HouseholdOut)
def get_household(ctx: HouseholdCtx) -> HouseholdOut:
    return household_out(ctx.household, ctx.role)


@router.patch("/households/{household_id}", response_model=HouseholdOut)
def update_household(body: HouseholdUpdate, ctx: OwnerCtx, db: DbSession) -> HouseholdOut:
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(ctx.household, field, value)
    db.commit()
    return household_out(ctx.household, ctx.role)
