import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.db.migrations import (
    apply_migrations,
    ensure_default_admin,
    ensure_default_crop_catalog,
)
from app.db.mongo import close_mongo_clients, get_database
from app.modules.admin.router import router as admin_router
from app.modules.allocation.router import router as allocation_router
from app.modules.analytics.router import router as analytics_router
from app.modules.auctions.router import router as auctions_router
from app.modules.auctions.router import ws_router as auctions_ws_router
from app.modules.auth.router import router as auth_router
from app.modules.demo.router import router as demo_router
from app.modules.farmers.router import buyers_router
from app.modules.farmers.router import router as farmers_router
from app.modules.ivr.router import exotel_router as ivr_exotel_router
from app.modules.ivr.router import router as ivr_router
from app.modules.listings.router import crops_router
from app.modules.listings.router import router as listings_router
from app.modules.logistics.router import router as logistics_router
from app.modules.market_prices.router import router as market_prices_router
from app.modules.notifications.router import router as notifications_router
from app.modules.notifications.router import ws_router as notifications_ws_router
from app.modules.orders.router import router as orders_router
from app.modules.system.router import router as system_router
from app.workers.runner import run_worker_cycle_loop


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize MongoDB collections/indexes on startup and close clients on shutdown."""
    settings = get_settings()
    db = get_database()
    await apply_migrations(db)
    if settings.app_env != "test":
        await ensure_default_crop_catalog(db)
        await ensure_default_admin(db)

    worker_stop = asyncio.Event()
    worker_task: asyncio.Task[None] | None = None
    if settings.run_in_process_worker and settings.app_env != "test":
        worker_task = asyncio.create_task(
            run_worker_cycle_loop(
                poll_interval_seconds=settings.worker_poll_interval_seconds,
                stop_event=worker_stop,
            )
        )

    try:
        yield
    finally:
        worker_stop.set()
        if worker_task is not None:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
        await close_mongo_clients()


def create_app() -> FastAPI:
    """Create and configure the PolamRaksha FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title="PolamRaksha API",
        description="PolamRaksha (పొలంరక్ష) agricultural surplus recovery platform API",
        version="0.1.0",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def enforce_max_payload_size(request: Request, call_next: object) -> object:
        content_length = request.headers.get("content-length")
        if content_length is not None and content_length.isdigit():
            if int(content_length) > settings.max_request_body_bytes:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={
                        "error": {
                            "code": "payload_too_large",
                            "message": "Request payload exceeds maximum allowed size",
                            "details": {},
                        }
                    },
                )
        return await call_next(request)  # type: ignore[operator]

    register_exception_handlers(application)

    api_v1_router = APIRouter(prefix=settings.api_v1_prefix)
    api_v1_router.include_router(system_router)
    api_v1_router.include_router(auth_router)
    api_v1_router.include_router(farmers_router)
    api_v1_router.include_router(buyers_router)
    api_v1_router.include_router(crops_router)
    api_v1_router.include_router(listings_router)
    api_v1_router.include_router(auctions_router)
    api_v1_router.include_router(allocation_router)
    api_v1_router.include_router(orders_router)
    api_v1_router.include_router(ivr_router)
    api_v1_router.include_router(ivr_exotel_router)
    api_v1_router.include_router(logistics_router)
    api_v1_router.include_router(market_prices_router)
    api_v1_router.include_router(notifications_router)
    api_v1_router.include_router(admin_router)
    api_v1_router.include_router(demo_router)
    api_v1_router.include_router(analytics_router)
    application.include_router(api_v1_router)
    application.include_router(auctions_ws_router)
    application.include_router(notifications_ws_router)

    return application


app = create_app()
