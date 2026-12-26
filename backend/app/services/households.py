"""Household and account provisioning shared by the CLI and tests."""

from __future__ import annotations

from functools import lru_cache
from zoneinfo import available_timezones

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.models import Household, HouseholdMember, ShoppingList, User


class ProvisioningError(ValueError):
    pass


@lru_cache(maxsize=1)
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def validate_timezone(name: str) -> str:
    if name not in _timezones():
        raise ValueError(f"unknown IANA timezone {name!r}")
    return name


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or len(normalized) > 254 or normalized.startswith("@"):
        raise ProvisioningError("a valid email address is required")
    return normalized


def create_local_user(db: Session, email: str, display_name: str, password: str) -> User:
    login_email = normalize_email(email)
    if db.scalar(select(User.id).where(User.login_email == login_email)) is not None:
        raise ProvisioningError("a user with that email already exists")
    name = display_name.strip()
    if not 1 <= len(name) <= 80:
        raise ProvisioningError("display name must be 1-80 characters")
    user = User(login_email=login_email, display_name=name, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    return user


def create_household(db: Session, name: str, timezone: str) -> Household:
    clean = name.strip()
    if not 1 <= len(clean) <= 80:
        raise ProvisioningError("household name must be 1-80 characters")
    try:
        validate_timezone(timezone)
    except ValueError as exc:
        raise ProvisioningError(str(exc)) from exc
    household = Household(name=clean, timezone=timezone)
    db.add(household)
    db.flush()
    db.add(ShoppingList(household_id=household.id, name="Shopping list"))  # spec §5.1
    db.flush()
    return household


def add_member(db: Session, household: Household, user: User, role: str) -> HouseholdMember:
    if role not in ("owner", "member"):
        raise ProvisioningError("role must be owner or member")
    member = HouseholdMember(household_id=household.id, user_id=user.id, role=role)
    db.add(member)
    db.flush()
    return member


def bootstrap_owner(
    db: Session, email: str, display_name: str, password: str, household_name: str, timezone: str
) -> tuple[User, Household]:
    """Create a local owner account and their household in one transaction."""
    user = create_local_user(db, email, display_name, password)
    household = create_household(db, household_name, timezone)
    add_member(db, household, user, "owner")
    return user, household
