import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AdminUserSummary(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str | None = None
    phone_number: str | None = None
    role: str
    is_active: bool
    district: str | None = None
    verification_status: str | None = None
    is_restricted: bool | None = None
    reliability_score: int | None = None
    created_at: datetime


class UpdateUserStatusRequest(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=300)
    approval_status: Literal["PENDING", "APPROVED", "REJECTED"] | None = None


class VerifyBuyerRequest(BaseModel):
    verification_status: Literal["VERIFIED", "REJECTED", "PENDING"]
    is_restricted: bool = False
    notes: str | None = Field(default=None, max_length=300)


class OperatorPermissionSummary(BaseModel):
    id: uuid.UUID
    operator_id: uuid.UUID
    operator_name: str
    farmer_id: uuid.UUID
    farmer_name: str
    is_active: bool
    consent_method: str
    granted_at: datetime
    revoked_at: datetime | None = None


class DisputeCaseSummary(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    raised_by_user_id: uuid.UUID
    reason: str
    status: str
    resolution_notes: str | None = None
    resolved_by_admin_id: uuid.UUID | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class ResolveDisputeRequest(BaseModel):
    status: Literal["UNDER_REVIEW", "RESOLVED"]
    resolution_notes: str = Field(min_length=3, max_length=500)


class AuditEventSummary(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    actor_role: str | None = None
    acting_as_farmer_id: uuid.UUID | None = None
    farmer_name: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    metadata_json: dict[str, Any]
    ip_address: str | None = None
    created_at: datetime


class IntegrationHealthItem(BaseModel):
    name: str
    configured: bool
    mode: str
    detail: str


class AdminOperationalOverview(BaseModel):
    total_farmers_count: int = 0
    total_buyers_count: int = 0
    verified_buyers_count: int = 0
    active_operators_count: int = 0
    active_listings_count: int = 0
    active_auctions_count: int
    pending_allocation_approvals_count: int = 0
    pending_confirmations_count: int
    confirmed_orders_count: int = 0
    completed_collections_count: int = 0
    expired_listings_count: int
    failed_collections_count: int
    recovery_events_count: int
    total_collected_grams: int = 0
    estimated_farmer_revenue_paise: int = 0
    reported_payments_paise: int = 0
    open_disputes_count: int
    pending_jobs_count: int
    failed_jobs_count: int
    unpublished_outbox_count: int
    integrations: list[IntegrationHealthItem]


class AdminAuctionSummary(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID
    farmer_id: uuid.UUID
    farmer_name: str
    crop_id: uuid.UUID
    crop_code: str | None = None
    crop_name_en: str | None = None
    crop_name_te: str | None = None
    crop_name_hi: str | None = None
    crop_name_ta: str | None = None
    total_quantity_grams: int
    available_quantity_grams: int
    min_bid_paise_per_kg: int
    bids_count: int
    status: str
    starts_at: datetime
    ends_at: datetime
    collection_deadline_at: datetime
    allocation_status: str
    order_ids: list[uuid.UUID] = Field(default_factory=list)
    is_simulated: bool = False


class AdminFailedCollectionSummary(BaseModel):
    order_id: uuid.UUID
    listing_id: uuid.UUID
    farmer_id: uuid.UUID
    farmer_name: str
    buyer_id: uuid.UUID
    buyer_name: str
    crop_code: str | None = None
    crop_name_en: str | None = None
    crop_name_te: str | None = None
    crop_name_hi: str | None = None
    crop_name_ta: str | None = None
    affected_quantity_grams: int
    pickup_deadline_at: datetime
    failure_timestamp: datetime
    failure_classification: str
    failure_reason: str | None = None
    payment_status: str
    recovery_eligible: bool
    recovery_status: str


class AdminRecoverySummary(BaseModel):
    original_order_id: uuid.UUID
    original_allocation_id: uuid.UUID
    listing_id: uuid.UUID
    farmer_name: str
    crop_name_en: str | None = None
    crop_name_te: str | None = None
    crop_name_hi: str | None = None
    crop_name_ta: str | None = None
    affected_quantity_grams: int
    recovery_trigger: str
    remaining_collection_deadline_at: datetime
    standby_buyers_count: int
    recovery_allocation_runs_count: int
    farmer_approval_status: str
    buyer_confirmation_status: str
    recovered_quantity_grams: int
    remaining_unallocated_grams: int
    final_outcome: str
    created_at: datetime

