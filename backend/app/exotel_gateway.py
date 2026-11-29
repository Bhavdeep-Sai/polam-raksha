"""Restricted public gateway for Exotel webhooks & Telugu WAV audio only."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.db.migrations import apply_migrations, ensure_default_crop_catalog
from app.db.mongo import close_mongo_clients, get_database
from app.modules.ivr.router import exotel_router


@asynccontextmanager
async def _gateway_lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    db = get_database()
    await apply_migrations(db)
    if settings.app_env != "test":
        await ensure_default_crop_catalog(db)
    yield
    await close_mongo_clients()


def create_exotel_gateway() -> FastAPI:
    """Create minimal ASGI app exposing ONLY Exotel webhook & audio endpoints."""
    settings = get_settings()
    configure_logging(settings.log_level)

    gateway = FastAPI(
        title="PolamRaksha Exotel Gateway",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=_gateway_lifespan,
    )
    register_exception_handlers(gateway)

    @gateway.get("/health", include_in_schema=False)
    async def gateway_health() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "exotel-gateway"})

    gateway.include_router(exotel_router, prefix=settings.api_v1_prefix)
    return gateway


app = create_exotel_gateway()
