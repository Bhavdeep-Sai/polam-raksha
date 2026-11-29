"""Pydantic document models for orders, collection records, and disputes."""

import enum
import uuid
from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class OrderStatus(enum.StrEnum):
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    CONFIRMED = "CONFIRMED"
    IN_TRANSIT = "IN_TRANSIT"
    COLLECTED = "COLLECTED"
    CANCELLED_BY_BUYER = "CANCELLED_BY_BUYER"
    RECOVERED = "RECOVERED"
    EXPIRED = "EXPIRED"


class Order(MongoDocument):
    allocation_id: uuid.UUID
    listing_id: uuid.UUID
    farmer_id: uuid.UUID
    buyer_id: uuid.UUID
    status: OrderStatus = OrderStatus.PENDING_CONFIRMATION
    quantity_grams: int = Field(gt=0)
    unit_price_paise_per_kg: int = Field(default=0, ge=0)
    total_amount_paise: int = Field(ge=0)
    transport_cost_paise: int = Field(default=0, ge=0)
    pickup_deadline_at: datetime
    payment_method: str | None = None
    payment_status: str = "UNREPORTED"
    payment_reported_paise: int = Field(default=0, ge=0)
    payment_reference: str | None = None
    payment_acknowledged_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    recovered_from_order_id: uuid.UUID | None = None
    is_simulated: bool = False
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class CollectionRecord(MongoDocument):
    order_id: uuid.UUID
    collected_quantity_grams: int = Field(gt=0)
    collected_at: datetime = Field(default_factory=utc_now)
    recorded_by_user_id: uuid.UUID
    notes: str | None = None


class DisputeCase(MongoDocument):
    order_id: uuid.UUID
    raised_by_user_id: uuid.UUID
    reason: str
    status: str = "OPEN"
    resolution_notes: str | None = None
    resolved_by_admin_id: uuid.UUID | None = None
    created_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None
