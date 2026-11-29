from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.db.mongo import get_db
from app.modules.system.schemas import HealthResponse, ReadinessResponse
from app.modules.system.service import get_health_status, get_readiness_status

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service liveness check",
)
async def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return basic liveness status without external dependencies."""
    return get_health_status(settings)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Service readiness check",
)
async def readiness_check(
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> ReadinessResponse:
    """Verify MongoDB replica-set connectivity for readiness probes."""
    return await get_readiness_status(db)
