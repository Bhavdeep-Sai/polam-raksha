import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.users.models import UserRole


class OtpRequestPayload(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    purpose: Literal["REGISTER", "VERIFY_PHONE", "RESET_PIN"] = "REGISTER"


class OtpRequestResponse(BaseModel):
    phone_number: str
    purpose: str
    expires_in_seconds: int
    delivery_channel: Literal["sms_provider", "local_dev_preview", "demo_fallback"]
    auth_mode: Literal["real_sms", "demo_fallback", "local_dev"] = "local_dev"
    is_demo_mode: bool = False
    demo_otp_preview: str | None = None
    dev_otp_preview: str | None = None
    cooldown_seconds: int = 60
    message: str | None = None


class OtpVerifyPayload(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    otp: str = Field(pattern=r"^\d{6}$")
    purpose: Literal["REGISTER", "VERIFY_PHONE", "RESET_PIN"] = "REGISTER"


class OtpVerifyResponse(BaseModel):
    phone_number: str
    purpose: str
    verified: bool
    is_phone_verified: bool


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    role: Literal[UserRole.FARMER, UserRole.BUYER, UserRole.OPERATOR]
    phone_number: str = Field(min_length=10, max_length=20)
    pin: str = Field(pattern=r"^\d{4,6}$")
    otp: str = Field(pattern=r"^\d{6}$")
    preferred_language: Literal["te", "en", "hi", "ta"] = "te"

    # Optional farmer profile fields
    village: str | None = Field(default=None, max_length=120)
    mandal: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    exact_pickup_address: str | None = Field(default=None, max_length=500)

    # Optional buyer profile fields
    business_name: str | None = Field(default=None, max_length=180)
    buyer_type: str | None = Field(default="wholesaler", max_length=60)


class PinLoginRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    pin: str = Field(pattern=r"^\d{4,6}$")


class PinResetRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    otp: str = Field(pattern=r"^\d{6}$")
    new_pin: str = Field(pattern=r"^\d{4,6}$")


class DeactivateAccountRequest(BaseModel):
    pin: str = Field(pattern=r"^\d{4,6}$")
    consent_confirmed: bool = True
    anonymize_personal_data: bool = True


class RefreshRequest(BaseModel):
    refresh_token: str | None = None


class UserSummary(BaseModel):
    id: uuid.UUID
    full_name: str
    phone_number: str | None = None
    is_phone_verified: bool = False
    role: UserRole
    preferred_language: str
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    user: UserSummary


class LogoutResponse(BaseModel):
    status: Literal["logged_out"] = "logged_out"
