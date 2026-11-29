"""Pydantic API schemas for production order management and buyer reliability."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.orders.models import OrderStatus

PaymentMethod = Literal["CASH", "UPI", "OTHER"]


class OrderSummaryResponse(BaseModel):
    id: uuid.UUID
    allocation_id: uuid.UUID
    listing_id: uuid.UUID
    crop_code: str | None = None
    crop_name_en: str | None = None
    crop_name_te: str | None = None
    crop_name_hi: str | None = None
    crop_name_ta: str | None = None
    farmer_id: uuid.UUID
    buyer_id: uuid.UUID
    status: OrderStatus
    quantity_grams: int
    unit_price_paise_per_kg: int
    total_amount_paise: int
    transport_cost_paise: int
    pickup_deadline_at: datetime
    collected_quantity_grams: int | None = None
    payment_method: str | None = None
    payment_status: str = "UNREPORTED"
    payment_reported_paise: int = 0
    payment_reference: str | None = None
    payment_acknowledged_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    recovered_from_order_id: uuid.UUID | None = None
    is_simulated: bool
    version: int
    created_at: datetime
    updated_at: datetime


class ConfirmOrderRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class CancelOrderRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class CollectOrderRequest(BaseModel):
    collected_quantity_grams: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class PaymentAckRequest(BaseModel):
    payment_method: PaymentMethod
    amount_paise: int = Field(gt=0)
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=300)


class DisputeOrderRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class ReliabilityEventItem(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID | None
    event_type: str
    score_delta: int
    reason: str
    created_at: datetime


class BuyerReliabilitySummaryResponse(BaseModel):
    buyer_id: uuid.UUID
    reliability_score: int
    completed_orders: int
    cancelled_orders: int
    has_sufficient_history: bool
    events: list[ReliabilityEventItem]

