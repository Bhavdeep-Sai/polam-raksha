"""Pydantic document model for user notifications."""

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class NotificationStatus(enum.StrEnum):
    PENDING = "PENDING"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    ACKNOWLEDGED = "ACKNOWLEDGED"


class Notification(MongoDocument):
    user_id: uuid.UUID
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: str = "GENERAL"
    channel: str = "in_app"
    status: str = "DELIVERED"
    title: str
    body: str
    provider_message: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    is_read: bool = False
    delivered_at: datetime | None = None
    acknowledged_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
