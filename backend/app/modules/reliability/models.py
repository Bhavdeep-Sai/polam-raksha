"""Pydantic document model for buyer reliability events."""

import uuid
from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class BuyerReliabilityEvent(MongoDocument):
    buyer_id: uuid.UUID
    order_id: uuid.UUID | None = None
    event_type: str
    score_delta: int
    reason: str
    created_at: datetime = Field(default_factory=utc_now)
