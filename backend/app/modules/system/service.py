import logging
from typing import Any

from fastapi import status
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.core.errors import AppError
from app.db.mongo import check_db_connection
from app.modules.system.schemas import HealthResponse, ReadinessResponse
from app.shared.time import utc_now

logger = logging.getLogger(__name__)


def get_health_status(settings: Settings) -> HealthResponse:
    """Return service liveness metadata."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        timestamp_utc=utc_now(),
    )


async def get_readiness_status(db: AsyncDatabase[dict[str, Any]]) -> ReadinessResponse:
    """Verify MongoDB replica-set readiness or raise a 503 AppError."""
    try:
        await check_db_connection(db)
    except PyMongoError as exc:
        logger.warning("Database readiness check failed: %s", exc)
        raise AppError(
            code="database_unavailable",
            message="Database connection is not ready",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    return ReadinessResponse(
        status="ready",
        database="connected",
        timestamp_utc=utc_now(),
    )
