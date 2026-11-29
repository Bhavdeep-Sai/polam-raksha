"""Pydantic document models for crop catalog and produce listings."""

import enum
import uuid
from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class ListingStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    PARTIALLY_ALLOCATED = "PARTIALLY_ALLOCATED"
    FULLY_ALLOCATED = "FULLY_ALLOCATED"
    ALLOCATED = "ALLOCATED"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class CropCatalog(MongoDocument):
    code: str
    name_en: str
    name_te: str
    name_hi: str | None = None
    name_ta: str | None = None
    unit_label_en: str = "kg"
    unit_label_te: str = "కిలో"
    default_shelf_life_hours: int = Field(default=48, gt=0)
    is_active: bool = True


class ProduceListing(MongoDocument):
    farmer_id: uuid.UUID
    created_by_user_id: uuid.UUID
    crop_id: uuid.UUID
    status: ListingStatus = ListingStatus.ACTIVE
    total_quantity_grams: int = Field(gt=0)
    available_quantity_grams: int = Field(ge=0)
    reserved_quantity_grams: int = Field(default=0, ge=0)
    collected_quantity_grams: int = Field(default=0, ge=0)
    floor_price_paise_per_kg: int = Field(gt=0)
    harvested_at: datetime
    spoilage_deadline_at: datetime
    approx_location_label: str
    approx_latitude: float | None = None
    approx_longitude: float | None = None
    exact_pickup_address: str
    exact_latitude: float | None = None
    exact_longitude: float | None = None
    quality_grade: str = "GRADE_A"
    photo_urls_json: list[str] = Field(default_factory=list)
    transport_responsibility: str = "BUYER_PICKUP"
    auto_allocate_approved: bool = False
    urgency_option: str = "WITHIN_24H"
    is_direct_offer_mode: bool = False
    bidding_initial_close_at: datetime | None = None
    bidding_hard_close_at: datetime | None = None
    farmer_approval_deadline_at: datetime | None = None
    buyer_confirmation_deadline_at: datetime | None = None
    recovery_deadline_at: datetime | None = None
    is_simulated: bool = False
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
