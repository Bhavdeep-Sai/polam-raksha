import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.auctions.models import AuctionStatus
from app.modules.listings.deadline_policy import UrgencyOption
from app.modules.listings.models import ListingStatus

QuantityUnit = Literal["GRAM", "KG", "QUINTAL"]
QualityGrade = Literal["GRADE_A", "GRADE_B", "STANDARD"]
TransportResponsibility = Literal["BUYER_PICKUP"]


class CropCatalogItem(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_te: str
    name_hi: str | None = None
    name_ta: str | None = None
    unit_label_en: str
    unit_label_te: str
    default_shelf_life_hours: int
    is_active: bool = True


class CreateCropRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    name_en: str = Field(min_length=2, max_length=80)
    name_te: str = Field(min_length=1, max_length=80)
    name_hi: str | None = Field(default=None, max_length=80)
    name_ta: str | None = Field(default=None, max_length=80)
    unit_label_en: str = Field(default="kg", min_length=1, max_length=20)
    unit_label_te: str = Field(default="కిలో", min_length=1, max_length=20)
    default_shelf_life_hours: int = Field(default=48, gt=0, le=720)


class UpdateCropRequest(BaseModel):
    name_en: str | None = Field(default=None, min_length=2, max_length=80)
    name_te: str | None = Field(default=None, min_length=1, max_length=80)
    name_hi: str | None = Field(default=None, max_length=80)
    name_ta: str | None = Field(default=None, max_length=80)
    unit_label_en: str | None = Field(default=None, min_length=1, max_length=20)
    unit_label_te: str | None = Field(default=None, min_length=1, max_length=20)
    default_shelf_life_hours: int | None = Field(default=None, gt=0, le=720)
    is_active: bool | None = None


class PublicListingResponse(BaseModel):
    """Public listing view exposing only approximate location (never farmer PII)."""

    id: uuid.UUID
    crop_id: uuid.UUID
    crop_code: str | None = None
    crop_name_en: str | None = None
    crop_name_te: str | None = None
    crop_name_hi: str | None = None
    crop_name_ta: str | None = None
    status: ListingStatus
    available_quantity_grams: int
    floor_price_paise_per_kg: int
    harvested_at: datetime
    spoilage_deadline_at: datetime
    approx_location_label: str
    approx_latitude: float | None
    approx_longitude: float | None
    quality_grade: str
    transport_responsibility: str
    urgency_option: str
    is_direct_offer_mode: bool
    is_simulated: bool


class FarmerListingDetailResponse(PublicListingResponse):
    """Owner/assigned-operator view including inventory breakdown and auction schedule."""

    farmer_id: uuid.UUID
    created_by_user_id: uuid.UUID
    total_quantity_grams: int
    reserved_quantity_grams: int
    collected_quantity_grams: int
    auto_allocate_approved: bool
    bidding_initial_close_at: datetime | None
    bidding_hard_close_at: datetime | None
    farmer_approval_deadline_at: datetime | None
    buyer_confirmation_deadline_at: datetime | None
    recovery_deadline_at: datetime | None
    auction_id: uuid.UUID | None
    auction_status: AuctionStatus | None


class CreateListingRequest(BaseModel):
    farmer_id: uuid.UUID | None = None
    crop_id: uuid.UUID
    quantity_value: float | None = Field(default=None, gt=0)
    quantity_unit: QuantityUnit = "KG"
    total_quantity_grams: int | None = Field(default=None, gt=0)
    floor_price_paise_per_kg: int = Field(gt=0)
    harvested_at: datetime
    spoilage_deadline_at: datetime | None = None
    urgency_option: UrgencyOption = "WITHIN_24H"
    quality_grade: QualityGrade = "GRADE_A"
    photo_urls: list[str] = Field(default_factory=list, max_length=5)
    transport_responsibility: TransportResponsibility = "BUYER_PICKUP"
    auto_allocate_approved: bool = False
    approx_location_label: str = Field(min_length=2, max_length=180)
    approx_latitude: float | None = None
    approx_longitude: float | None = None
    exact_pickup_address: str = Field(min_length=3, max_length=500)
    consent_confirmed: bool = True

    @field_validator("photo_urls")
    @classmethod
    def validate_photo_urls(cls, value: list[str]) -> list[str]:
        for url in value:
            if len(url) > 500 or not (url.startswith("https://") or url.startswith("http://")):
                raise ValueError(
                    "Photo URLs must start with http:// or https:// and be <= 500 chars"
                )
        return value


class UpdateListingRequest(BaseModel):
    floor_price_paise_per_kg: int | None = Field(default=None, gt=0)
    status: ListingStatus | None = None
    consent_confirmed: bool | None = None


class SchedulePreviewRequest(BaseModel):
    urgency_option: UrgencyOption
    custom_collection_deadline_at: datetime | None = None


class SchedulePreviewResponse(BaseModel):
    urgency_option: UrgencyOption
    is_direct_offer_mode: bool
    auction_opens_at: datetime
    initial_bidding_close_at: datetime
    hard_bidding_close_at: datetime
    farmer_approval_deadline_at: datetime
    buyer_confirmation_deadline_at: datetime
    recovery_deadline_at: datetime
    collection_deadline_at: datetime

