"""MongoDB-backed atomic HTTP rate limiter."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.shared.time import utc_now

RATE_LIMITS_COLLECTION = "rate_limits"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def enforce_mongo_rate_limit(
    db: AsyncDatabase[dict[str, Any]],
    *,
    key: str,
    max_requests: int,
    window_seconds: int,
    now: datetime | None = None,
) -> None:
    """Atomically increment and enforce a MongoDB-backed fixed-window rate limit."""
    current_time = _ensure_utc(now or utc_now())
    col = db[RATE_LIMITS_COLLECTION]

    existing = await col.find_one({"_id": key})
    if existing is None or _ensure_utc(existing["window_expires_at"]) <= current_time:
        await col.update_one(
            {"_id": key},
            {
                "$set": {
                    "count": 1,
                    "window_expires_at": current_time + timedelta(seconds=window_seconds),
                    "updated_at": current_time,
                }
            },
            upsert=True,
        )
        return

    updated = await col.find_one_and_update(
        {"_id": key, "window_expires_at": {"$gt": current_time}},
        {"$inc": {"count": 1}, "$set": {"updated_at": current_time}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is not None and int(updated["count"]) > max_requests:
        raise AppError(
            code="rate_limit_exceeded",
            message="Too many requests. Please wait before trying again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

