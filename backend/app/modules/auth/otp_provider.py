"""Provider-independent OTP delivery & verification adapters (Message Central, Exotel, Local)."""

import asyncio
import base64
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.modules.auth.phone_utils import to_national_10_digits
from app.shared.time import utc_now

logger = logging.getLogger(__name__)

_BALANCE_EXHAUSTED_KEYWORDS = (
    "insufficient",
    "balance",
    "credit",
    "wallet",
    "fund",
    "exhausted",
    "recharge",
)


@dataclass
class OtpDeliveryResult:
    channel: str
    accepted: bool
    provider_message_id: str | None = None
    verification_id: str | None = None
    timeout_seconds: int | None = None
    credits_exhausted: bool = False
    reused: bool = False
    provider_code: int | None = None
    error: str | None = None


@dataclass
class OtpVerificationResult:
    verified: bool
    error_code: str | None = None
    error_message: str | None = None
    provider_code: int | None = None


class OtpDeliveryProvider(Protocol):
    async def send_otp(self, *, phone_number: str, otp: str, purpose: str) -> OtpDeliveryResult:
        """Dispatch an OTP to the given phone number."""
        ...


class OtpVerificationProvider(Protocol):
    async def verify_otp(
        self, *, phone_number: str, verification_id: str, code: str
    ) -> OtpVerificationResult:
        """Validate an OTP code against an external verificationId."""
        ...


class LocalDevOtpProvider:
    """Development/test adapter; never sends real SMS."""

    async def send_otp(self, *, phone_number: str, otp: str, purpose: str) -> OtpDeliveryResult:
        logger.info("LocalDevOtpProvider generated %s OTP challenge", purpose)
        return OtpDeliveryResult(channel="local_dev_preview", accepted=True)


class ExotelSmsOtpProvider:
    """Exotel India transactional SMS adapter with TRAI DLT entity/template support."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send_otp(self, *, phone_number: str, otp: str, purpose: str) -> OtpDeliveryResult:
        s = self._settings
        if (
            not s.exotel_account_sid
            or not s.exotel_api_key
            or not s.exotel_api_token
            or not s.exotel_sender_id
        ):
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=False,
                error="Exotel SMS credentials are not configured",
            )

        url = (
            f"https://{s.exotel_subdomain}/v1/Accounts/{s.exotel_account_sid}/Sms/send.json"
        )
        body = (
            f"Your PolamRaksha verification code is {otp}. "
            f"Valid for 5 minutes. Do not share this code."
        )
        data: dict[str, str] = {
            "From": s.exotel_sender_id,
            "To": phone_number,
            "Body": body,
            "SmsType": "transactional",
        }
        if s.exotel_dlt_entity_id:
            data["DltEntityId"] = s.exotel_dlt_entity_id
        if s.exotel_dlt_otp_template_id:
            data["DltTemplateId"] = s.exotel_dlt_otp_template_id

        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    url,
                    data=data,
                    auth=(s.exotel_api_key, s.exotel_api_token),
                )
            if resp.status_code >= 400:
                return OtpDeliveryResult(
                    channel="sms_provider",
                    accepted=False,
                    error=f"Exotel SMS rejected with HTTP {resp.status_code}",
                )
            payload = resp.json()
            sid = payload.get("SMSMessage", {}).get("Sid")
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=True,
                provider_message_id=str(sid) if sid else None,
            )
        except Exception as exc:
            logger.warning("Exotel SMS dispatch failed: %s", exc)
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=False,
                error="SMS provider unreachable",
            )


class MessageCentralOtpProvider:
    """Message Central VerifyNow v3 SMS OTP provider with token caching & renewal."""

    _token_lock = asyncio.Lock()
    _cached_token: str | None = None
    _cached_token_expires_at: datetime | None = None

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @classmethod
    def clear_token_cache(cls) -> None:
        """Reset cached auth token (primarily for tests)."""
        cls._cached_token = None
        cls._cached_token_expires_at = None

    def _has_token_credentials(self) -> bool:
        s = self._settings
        return bool(s.message_central_customer_id and s.message_central_password)

    async def _get_auth_token(self, *, force_refresh: bool = False) -> str | None:
        s = self._settings
        now = utc_now()

        if not force_refresh:
            if (
                MessageCentralOtpProvider._cached_token
                and MessageCentralOtpProvider._cached_token_expires_at
                and MessageCentralOtpProvider._cached_token_expires_at > now
            ):
                return MessageCentralOtpProvider._cached_token
            if s.message_central_auth_token and not self._has_token_credentials():
                return s.message_central_auth_token
            if s.message_central_auth_token and MessageCentralOtpProvider._cached_token is None:
                MessageCentralOtpProvider._cached_token = s.message_central_auth_token
                MessageCentralOtpProvider._cached_token_expires_at = now + timedelta(
                    seconds=s.message_central_token_ttl_seconds
                )
                return MessageCentralOtpProvider._cached_token

        if not self._has_token_credentials():
            return s.message_central_auth_token

        async with MessageCentralOtpProvider._token_lock:
            now = utc_now()
            if (
                not force_refresh
                and MessageCentralOtpProvider._cached_token
                and MessageCentralOtpProvider._cached_token_expires_at
                and MessageCentralOtpProvider._cached_token_expires_at > now
            ):
                return MessageCentralOtpProvider._cached_token

            encoded_key = base64.b64encode(
                (s.message_central_password or "").encode("utf-8")
            ).decode("ascii")
            params: dict[str, str] = {
                "customerId": s.message_central_customer_id or "",
                "key": encoded_key,
                "scope": "NEW",
                "country": s.message_central_country_code,
            }
            if s.message_central_email:
                params["email"] = s.message_central_email

            url = f"{s.message_central_base_url}/auth/v1/authentication/token"
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    logger.warning(
                        "Message Central token generation failed with HTTP %s", resp.status_code
                    )
                    return None
                body = resp.json()
                token = body.get("token") or (body.get("data") or {}).get("token")
                if not token:
                    logger.warning("Message Central token response did not include a token")
                    return None
                MessageCentralOtpProvider._cached_token = str(token)
                MessageCentralOtpProvider._cached_token_expires_at = now + timedelta(
                    seconds=s.message_central_token_ttl_seconds
                )
                return MessageCentralOtpProvider._cached_token
            except Exception as exc:
                logger.warning("Message Central token request error: %s", exc)
                return None

    @staticmethod
    def _is_credits_exhausted(http_status: int, response_code: int | None, message: str) -> bool:
        if http_status == 402:
            return True
        lowered = message.lower()
        if any(kw in lowered for kw in _BALANCE_EXHAUSTED_KEYWORDS):
            return True
        # Code 800 alone may mean per-number limit OR account limit; only treat as exhausted
        # if the provider message explicitly indicates balance/credit/allowance exhaustion.
        if response_code == 800 and "allowance" in lowered:
            return True
        return False

    async def send_otp(self, *, phone_number: str, otp: str, purpose: str) -> OtpDeliveryResult:
        del otp, purpose  # Provider generates & delivers the real OTP
        s = self._settings
        token = await self._get_auth_token()
        if not token:
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=False,
                error="Message Central authentication credentials are not configured",
            )

        try:
            mobile_10 = to_national_10_digits(phone_number)
        except ValueError as exc:
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=False,
                error=str(exc),
            )

        url = f"{s.message_central_base_url}/verification/v3/send"
        params: dict[str, str] = {
            "countryCode": s.message_central_country_code,
            "flowType": "SMS",
            "mobileNumber": mobile_10,
            "otpLength": str(s.otp_length),
        }
        if s.message_central_customer_id:
            params["customerId"] = s.message_central_customer_id

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, params=params, headers={"authToken": token})
                if resp.status_code == 401 and self._has_token_credentials():
                    refreshed = await self._get_auth_token(force_refresh=True)
                    if refreshed:
                        resp = await client.post(
                            url, params=params, headers={"authToken": refreshed}
                        )

            payload: dict[str, Any] = {}
            try:
                payload = resp.json()
            except Exception:
                payload = {}

            resp_code = payload.get("responseCode")
            resp_msg = str(payload.get("message") or "")
            data = payload.get("data") or {}
            if not isinstance(data, dict):
                data = {}

            if resp.status_code == 200 and resp_code in (200, "200"):
                ver_id = data.get("verificationId")
                if not ver_id:
                    return OtpDeliveryResult(
                        channel="sms_provider",
                        accepted=False,
                        provider_code=200,
                        error="Provider returned success without verificationId",
                    )
                raw_timeout = data.get("timeout")
                provider_timeout = (
                    int(float(raw_timeout))
                    if raw_timeout is not None and str(raw_timeout).replace(".", "", 1).isdigit()
                    else 0
                )
                # Message Central often returns "30.0" as resend timeout; never shrink
                # local challenge validity below configured otp_expiry_seconds (e.g. 300s).
                timeout_sec = max(s.otp_expiry_seconds, provider_timeout)
                return OtpDeliveryResult(
                    channel="sms_provider",
                    accepted=True,
                    verification_id=str(ver_id),
                    provider_message_id=str(ver_id),
                    timeout_seconds=max(30, timeout_sec),
                    provider_code=200,
                )

            # 506 REQUEST_ALREADY_EXISTS: reuse active verificationId if returned
            if resp_code in (506, "506") and data.get("verificationId"):
                ver_id = str(data["verificationId"])
                return OtpDeliveryResult(
                    channel="sms_provider",
                    accepted=True,
                    verification_id=ver_id,
                    provider_message_id=ver_id,
                    timeout_seconds=s.otp_expiry_seconds,
                    reused=True,
                    provider_code=506,
                )

            numeric_code = (
                int(str(resp_code)) if resp_code is not None and str(resp_code).isdigit() else None
            )
            exhausted = self._is_credits_exhausted(resp.status_code, numeric_code, resp_msg)
            logger.warning(
                "Message Central send rejected: http=%s responseCode=%s msg=%s exhausted=%s",
                resp.status_code,
                numeric_code,
                resp_msg,
                exhausted,
            )
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=False,
                credits_exhausted=exhausted,
                provider_code=numeric_code,
                error=resp_msg or f"Message Central rejected with HTTP {resp.status_code}",
            )
        except Exception as exc:
            logger.warning("Message Central send error: %s", exc)
            return OtpDeliveryResult(
                channel="sms_provider",
                accepted=False,
                error="SMS verification service temporarily unreachable",
            )

    async def verify_otp(
        self, *, phone_number: str, verification_id: str, code: str
    ) -> OtpVerificationResult:
        s = self._settings
        token = await self._get_auth_token()
        if not token:
            return OtpVerificationResult(
                verified=False,
                error_code="otp_service_unavailable",
                error_message="SMS verification service is not configured",
            )

        try:
            mobile_10 = to_national_10_digits(phone_number)
        except ValueError as exc:
            return OtpVerificationResult(
                verified=False,
                error_code="invalid_phone",
                error_message=str(exc),
            )

        url = f"{s.message_central_base_url}/verification/v3/validateOtp"
        params: dict[str, str] = {
            "verificationId": verification_id,
            "code": code,
            "countryCode": s.message_central_country_code,
            "mobileNumber": mobile_10,
        }
        if s.message_central_customer_id:
            params["customerId"] = s.message_central_customer_id

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, params=params, headers={"authToken": token})
                if resp.status_code == 401 and self._has_token_credentials():
                    refreshed = await self._get_auth_token(force_refresh=True)
                    if refreshed:
                        resp = await client.get(
                            url, params=params, headers={"authToken": refreshed}
                        )

            payload: dict[str, Any] = {}
            try:
                payload = resp.json()
            except Exception:
                payload = {}

            resp_code = payload.get("responseCode")
            numeric_code = (
                int(str(resp_code)) if resp_code is not None and str(resp_code).isdigit() else None
            )
            resp_msg = str(payload.get("message") or "")
            data = payload.get("data") or {}
            if not isinstance(data, dict):
                data = {}
            ver_status = str(data.get("verificationStatus") or "").upper()

            if (
                resp.status_code == 200
                and numeric_code == 200
                and ver_status == "VERIFICATION_COMPLETED"
            ):
                return OtpVerificationResult(verified=True, provider_code=200)

            if numeric_code == 702:
                return OtpVerificationResult(
                    verified=False,
                    error_code="invalid_otp",
                    error_message="Invalid OTP code",
                    provider_code=702,
                )
            if numeric_code == 705:
                return OtpVerificationResult(
                    verified=False,
                    error_code="otp_expired",
                    error_message="OTP has expired. Please request a new OTP.",
                    provider_code=705,
                )
            if numeric_code == 703:
                return OtpVerificationResult(
                    verified=False,
                    error_code="otp_already_used",
                    error_message="This OTP has already been used. Please request a new OTP.",
                    provider_code=703,
                )
            if numeric_code == 505:
                return OtpVerificationResult(
                    verified=False,
                    error_code="otp_not_found",
                    error_message="OTP session not found. Please request a new OTP.",
                    provider_code=505,
                )
            if numeric_code == 800:
                return OtpVerificationResult(
                    verified=False,
                    error_code="otp_attempts_exceeded",
                    error_message="Too many failed OTP attempts. Please request a new OTP.",
                    provider_code=800,
                )
            if numeric_code == 700:
                return OtpVerificationResult(
                    verified=False,
                    error_code="invalid_otp",
                    error_message="OTP verification failed. Please check the code and try again.",
                    provider_code=700,
                )
            if numeric_code in (400, 501, 511):
                return OtpVerificationResult(
                    verified=False,
                    error_code="otp_bad_request",
                    error_message=resp_msg or "Invalid OTP verification request",
                    provider_code=numeric_code,
                )

            return OtpVerificationResult(
                verified=False,
                error_code="otp_service_unavailable",
                error_message=resp_msg or "Unable to verify OTP with SMS provider",
                provider_code=numeric_code,
            )
        except Exception as exc:
            logger.warning("Message Central validateOtp error: %s", exc)
            return OtpVerificationResult(
                verified=False,
                error_code="otp_service_unavailable",
                error_message="SMS verification service temporarily unreachable",
            )


def get_otp_delivery_provider(settings: Settings) -> OtpDeliveryProvider:
    if settings.otp_provider == "message_central":
        return MessageCentralOtpProvider(settings)
    if settings.otp_provider == "exotel_sms":
        return ExotelSmsOtpProvider(settings)
    return LocalDevOtpProvider()
