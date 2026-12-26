"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.base import NAMING_CONVENTION, Base
from app.models.capture import (
    FoodFind,
    FoodFindImage,
    ProductLookupCache,
    ScanSession,
    ScanSessionItem,
)
from app.models.catalog import Category, Location, Product
from app.models.identity import AuthSession, Household, HouseholdMember, User
from app.models.inventory import IdempotencyRecord, InventoryBatch, PurchaseLine, StockEvent
from app.models.recipes import Recipe, RecipeCook, RecipeIngredient
from app.models.shopping import (
    PurchaseReceipt,
    PurchaseReceiptImage,
    ShoppingItem,
    ShoppingList,
    StockThreshold,
)

__all__ = [
    "NAMING_CONVENTION",
    "AuthSession",
    "Base",
    "Category",
    "FoodFind",
    "FoodFindImage",
    "Household",
    "HouseholdMember",
    "IdempotencyRecord",
    "InventoryBatch",
    "Location",
    "Product",
    "ProductLookupCache",
    "PurchaseLine",
    "PurchaseReceipt",
    "PurchaseReceiptImage",
    "Recipe",
    "RecipeCook",
    "RecipeIngredient",
    "ScanSession",
    "ScanSessionItem",
    "ShoppingItem",
    "ShoppingList",
    "StockEvent",
    "StockThreshold",
    "User",
]
