from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "PolamRaksha"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    jwt_secret_key: str = Field(
        default="change-me-in-local-env-min-32-chars",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, ge=5, le=1440)
    jwt_refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    pin_max_failed_attempts: int = Field(default=5, ge=3, le=20)
    pin_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    otp_length: int = Field(default=6, ge=4, le=8)
    otp_expiry_seconds: int = Field(default=600, ge=30, le=900)
    otp_resend_cooldown_seconds: int = Field(default=60, ge=5, le=300)
    otp_max_attempts: int = Field(default=5, ge=3, le=10)
    otp_per_phone_max_requests: int = Field(default=5, ge=1, le=20)
    otp_per_ip_max_requests: int = Field(default=20, ge=1, le=100)
    otp_daily_sms_limit: int = Field(default=100, ge=1, le=10000)
    otp_demo_fallback_enabled: bool = False
    otp_demo_allowed_numbers: str = ""
    ivr_webhook_secret: str = Field(
        default="dev-ivr-webhook-secret-change-in-prod",
        min_length=12,
    )
    osrm_base_url: str | None = None
    osrm_timeout_seconds: float = Field(default=2.5, gt=0.2, le=15.0)
    data_gov_in_api_key: str | None = None
    market_price_stale_hours: int = Field(default=48, ge=1, le=720)
    cookie_secure: bool = False
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    max_request_body_bytes: int = Field(default=2_097_152, ge=1024, le=20_971_520)

    mongodb_uri: str = "mongodb://localhost:27018/polamraksha?directConnection=true"
    mongodb_db: str = "polamraksha"
    worker_poll_interval_seconds: int = Field(default=10, ge=1, le=3600)
    run_in_process_worker: bool = False
    demo_mode_enabled: bool = False
    enable_demo_seed: bool = False
    demo_auction_duration_seconds: int = Field(default=120, ge=15, le=3600)

    # External OTP / Telephony (Message Central VerifyNow + Exotel + DLT)
    otp_provider: Literal["local_dev", "exotel_sms", "message_central"] = "local_dev"
    message_central_base_url: str = "https://cpaas.messagecentral.com"
    message_central_customer_id: str | None = None
    message_central_email: str | None = None
    message_central_password: str | None = None
    message_central_auth_token: str | None = None
    message_central_country_code: str = "91"
    message_central_token_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    ivr_advanced_features_enabled: bool = False
    ivr_dynamic_audio_enabled: bool = False
    ivr_tunnel_provider: Literal["ngrok", "cloudflare", "custom"] = "ngrok"
    ivr_public_base_url: str | None = None
    exotel_account_sid: str | None = None
    exotel_app_id: str | None = None
    exotel_exophone: str = "04045900062"
    exotel_region: str = "singapore"
    exotel_api_key: str | None = None
    exotel_api_token: str | None = None
    exotel_subdomain: str = "api.exotel.com"
    exotel_sender_id: str | None = None
    exotel_dlt_entity_id: str | None = None
    exotel_dlt_otp_template_id: str | None = None

    # Persistent Produce Photo Storage (Local Dev or Cloudflare R2 / S3-compatible)
    storage_backend: Literal["local", "r2"] = "local"
    local_media_dir: str = "uploads"
    r2_endpoint_url: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    r2_bucket_name: str | None = None

    # Browser Web Push (VAPID)
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str | None = None

    @field_validator("api_v1_prefix")
    @classmethod
    def ensure_leading_slash(cls, value: str) -> str:
        if not value.startswith("/"):
            return f"/{value}"
        return value.rstrip("/")

    @field_validator("jwt_secret_key")
    @classmethod
    def reject_default_secret_in_production(cls, value: str, info: object) -> str:
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and value.startswith("change-me"):
            raise ValueError("JWT_SECRET_KEY must be overridden in production")
        return value

    @field_validator("ivr_webhook_secret")
    @classmethod
    def reject_default_ivr_secret_in_production(cls, value: str, info: object) -> str:
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and value.startswith("dev-"):
            raise ValueError("IVR_WEBHOOK_SECRET must be overridden in production")
        return value

    @field_validator("cookie_secure")
    @classmethod
    def require_secure_cookies_in_production(cls, value: bool, info: object) -> bool:
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and not value:
            raise ValueError("COOKIE_SECURE must be true in production")
        return value

    @field_validator("cors_origins")
    @classmethod
    def reject_localhost_or_wildcard_in_production(
        cls, value: list[str], info: object
    ) -> list[str]:
        data = getattr(info, "data", {})
        if data.get("app_env") == "production":
            for origin in value:
                if "*" in origin or "localhost" in origin or "127.0.0.1" in origin:
                    raise ValueError(
                        "CORS_ORIGINS cannot contain wildcard or localhost in production"
                    )
        return value

    @field_validator("ivr_public_base_url")
    @classmethod
    def validate_ivr_public_base_url(cls, value: str | None, info: object) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("IVR_PUBLIC_BASE_URL must be a valid http(s) URL")
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment or "@" in parsed.netloc:
            raise ValueError("IVR_PUBLIC_BASE_URL must contain only scheme and host[:port]")
        hostname = (parsed.hostname or "").lower()
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and (
            parsed.scheme != "https" or hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("IVR_PUBLIC_BASE_URL must use https and a public host in production")
        return cleaned

    @field_validator("demo_mode_enabled", "enable_demo_seed")
    @classmethod
    def reject_demo_in_production(cls, value: bool, info: object) -> bool:
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and value:
            raise ValueError("Demo mode and demo seeding cannot be enabled in production")
        return value

    @field_validator("otp_demo_fallback_enabled")
    @classmethod
    def validate_demo_otp_fallback_in_production(cls, value: bool, info: object) -> bool:
        # In production, demo OTP fallback is only permitted when explicitly scoped to
        # configured synthetic demo identities (enforced at startup via model/validator).
        return value

    @field_validator("message_central_base_url")
    @classmethod
    def validate_message_central_base_url(cls, value: str, info: object) -> str:
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("MESSAGE_CENTRAL_BASE_URL must be a valid http(s) URL")
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and parsed.scheme != "https":
            raise ValueError("MESSAGE_CENTRAL_BASE_URL must use https in production")
        return cleaned

    @model_validator(mode="after")
    def validate_production_otp_safety(self) -> "Settings":
        if self.app_env == "production" and self.otp_demo_fallback_enabled:
            if not self.demo_allowed_numbers_set:
                raise ValueError(
                    "OTP_DEMO_FALLBACK_ENABLED in production requires explicit synthetic "
                    "identities in OTP_DEMO_ALLOWED_NUMBERS"
                )
        return self

    @property
    def demo_allowed_numbers_set(self) -> set[str]:
        """Return normalized E.164 set of synthetic demo phone numbers."""
        from app.modules.auth.phone_utils import normalize_indian_phone

        result: set[str] = set()
        for raw in self.otp_demo_allowed_numbers.split(","):
            cleaned = raw.strip()
            if not cleaned:
                continue
            try:
                result.add(normalize_indian_phone(cleaned))
            except ValueError:
                continue
        return result


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
