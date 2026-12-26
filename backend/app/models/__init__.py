"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.base import NAMING_CONVENTION, Base
from app.models.catalog import Category, Location, Product
from app.models.identity import AuthSession, Household, HouseholdMember, User

__all__ = [
    "NAMING_CONVENTION",
    "AuthSession",
    "Base",
    "Category",
    "Household",
    "HouseholdMember",
    "Location",
    "Product",
    "User",
]
