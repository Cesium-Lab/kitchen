from typing import Any

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    capture,
    catalog,
    health,
    households,
    inventory,
    recipes,
    shopping,
    trips,
)
from app.schemas.common import ErrorEnvelope

# Declaring a default error response documents the §5.3 envelope for every operation
# (and replaces FastAPI's built-in HTTPValidationError schema, which we never return).
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    "default": {"model": ErrorEnvelope, "description": "Error (see error.code)"}
}

api_router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(households.router)
api_router.include_router(catalog.router)
api_router.include_router(inventory.router)
api_router.include_router(capture.router)
api_router.include_router(shopping.router)
api_router.include_router(trips.router)
api_router.include_router(recipes.router)
api_router.include_router(recipes.starter_router)
api_router.include_router(capture.images_router)
