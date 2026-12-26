"""ASGI entrypoint: ``uvicorn app.main:app``."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.router import api_router
from app.auth.throttle import LoginThrottle
from app.clock import Clock, utc_now
from app.config import Settings, get_settings
from app.db import build_engine
from app.errors import install_error_handlers
from app.integrations.product_lookup import DisabledLookup, OpenFoodFactsLookup, ProductLookup
from app.observability import RequestContextMiddleware, configure_logging
from app.services.scanning import LookupRateLimiter

API_TITLE = "Cesium Kitchen API"
API_VERSION = "0.2.0"


def build_lookup(settings: Settings) -> ProductLookup:
    if settings.product_lookup_enabled and settings.product_lookup_contact:
        return OpenFoodFactsLookup(
            contact=settings.product_lookup_contact,
            version=API_VERSION,
            timeout=settings.product_lookup_timeout_seconds,
        )
    return DisabledLookup()


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    clock: Clock = utc_now,
    product_lookup: ProductLookup | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.app_log_level)
    db_engine = engine or build_engine(settings)
    if settings.session_secret_file is None and settings.app_env == "development":
        logging.getLogger("kitchen.config").warning(
            "SESSION_SECRET_FILE not set: using a per-process CSRF key (development only)"
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if engine is None:  # only dispose engines we created
            db_engine.dispose()

    is_dev = settings.app_env == "development"
    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs" if is_dev else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = db_engine
    app.state.session_factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    app.state.clock = clock
    app.state.session_secret = settings.session_secret()
    app.state.product_lookup = product_lookup or build_lookup(settings)
    app.state.lookup_limiter = LookupRateLimiter(settings.product_lookup_per_minute)
    app.state.login_throttle = LoginThrottle(
        clock=clock,
        max_per_account=settings.login_max_failures_per_account,
        max_per_client=settings.login_max_failures_per_client,
        window=timedelta(minutes=settings.login_failure_window_minutes),
    )

    install_error_handlers(app)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    # Added last so it is outermost: request IDs and no-store apply to every response.
    app.add_middleware(RequestContextMiddleware)
    app.include_router(api_router)
    return app


def __getattr__(name: str) -> FastAPI:
    # Lazy module attribute so importing app.main (e.g. for OpenAPI export or tests)
    # does not require database configuration.
    if name == "app":
        return create_app()
    raise AttributeError(name)
