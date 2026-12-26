"""ASGI entrypoint: ``uvicorn app.main:app``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.router import api_router
from app.config import Settings, get_settings
from app.db import build_engine
from app.errors import install_error_handlers
from app.observability import RequestContextMiddleware, configure_logging

API_TITLE = "Cesium Kitchen API"
API_VERSION = "0.2.0"


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.app_log_level)
    db_engine = engine or build_engine(settings)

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
