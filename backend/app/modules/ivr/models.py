"""Pydantic document model for IVR sessions."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class IvrSession(MongoDocument):
    user_id: uuid.UUID | None = None
    caller_phone: str
    provider: str = "BROWSER_SIMULATOR"
    external_call_id: str | None = None
    last_webhook_id: str | None = None
    session_state: str = "AUTH_PIN"
    language: str = "te"
    retry_count: int = Field(default=0, ge=0)
    draft_json: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime = Field(default_factory=utc_now)
    last_activity_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime | None = None
    ended_at: datetime | None = None
