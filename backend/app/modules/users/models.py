"""Pydantic document models for users, profiles, assisted access, OTPs, and refresh tokens."""

import enum
import uuid
from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class UserRole(enum.StrEnum):
    FARMER = "FARMER"
    BUYER = "BUYER"
    OPERATOR = "OPERATOR"
    ADMIN = "ADMIN"


class User(MongoDocument):
    email: str | None = None
    phone_number: str | None = None
    full_name: str
    preferred_language: str = "te"
    role: UserRole
    password_hash: str | None = None
    pin_hash: str | None = None
    is_phone_verified: bool = False
    is_active: bool = True
    operator_approval_status: str | None = None
    failed_pin_attempts: int = Field(default=0, ge=0)
    pin_locked_until: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class RefreshToken(MongoDocument):
    user_id: uuid.UUID
    token_hash: str
    family_id: uuid.UUID
    expires_at: datetime
    revoked_at: datetime | None = None
    replaced_by_id: uuid.UUID | None = None
    created_at: datetime = Field(default_factory=utc_now)


class FarmerProfile(MongoDocument):
    user_id: uuid.UUID
    village: str
    mandal: str
    district: str
    state: str = "Andhra Pradesh"
    exact_pickup_address: str
    location_consent_given: bool = False
    latitude: float | None = None
    longitude: float | None = None
    approx_latitude: float | None = None
    approx_longitude: float | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class BuyerProfile(MongoDocument):
    user_id: uuid.UUID
    business_name: str
    buyer_type: str = "wholesaler"
    district: str
    state: str = "Andhra Pradesh"
    location_consent_given: bool = False
    latitude: float | None = None
    longitude: float | None = None
    gstin: str | None = None
    verification_status: str = "PENDING"
    is_restricted: bool = False
    reliability_score: int = Field(default=100, ge=0, le=100)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class AssistedAccessRelationship(MongoDocument):
    operator_id: uuid.UUID
    farmer_id: uuid.UUID
    is_active: bool = True
    consent_method: str = "IN_PERSON_VERBAL"
    notes: str | None = None
    granted_at: datetime = Field(default_factory=utc_now)
    revoked_at: datetime | None = None


class PhoneOtpChallenge(MongoDocument):
    phone_number: str
    purpose: str = "REGISTER"
    otp_hash: str
    delivery_channel: str = "local_dev"
    verification_id: str | None = None
    is_demo_fallback: bool = False
    attempts: int = Field(default=0, ge=0)
    expires_at: datetime
    verified_at: datetime | None = None
    consumed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
