"""Pydantic document models for auctions and immutable bid revisions."""

import enum
import uuid
from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class AuctionStatus(enum.StrEnum):
    SCHEDULED = "SCHEDULED"
    OPEN = "OPEN"
    CLOSING = "CLOSING"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class Auction(MongoDocument):
    listing_id: uuid.UUID
    status: AuctionStatus = AuctionStatus.SCHEDULED
    min_bid_paise_per_kg: int = Field(gt=0)
    min_increment_paise_per_kg: int = Field(default=50, gt=0)
    starts_at: datetime
    ends_at: datetime
    hard_close_at: datetime
    soft_close_trigger_seconds: int = Field(default=120, ge=0)
    soft_close_extension_seconds: int = Field(default=120, ge=0)
    soft_close_max_extension_seconds: int = Field(default=600, ge=0)
    soft_close_extended_seconds: int = Field(default=0, ge=0)
    version: int = Field(default=1, ge=1)
    closed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)


class BidRevision(MongoDocument):
    auction_id: uuid.UUID
    buyer_id: uuid.UUID
    revision_number: int = Field(gt=0)
    bid_price_paise_per_kg: int = Field(gt=0)
    requested_quantity_grams: int = Field(gt=0)
    min_acceptable_grams: int = Field(gt=0)
    estimated_collection_at: datetime
    transport_responsibility: str = "BUYER_PICKUP"
    estimated_transport_cost_paise: int = Field(default=0, ge=0)
    standby_until: datetime
    idempotency_key: str
    is_active: bool = True
    created_at: datetime = Field(default_factory=utc_now)
