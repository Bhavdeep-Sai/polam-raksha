"""Provider-independent OTP delivery adapter for local dev and Indian DLT SMS."""

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class OtpDeliveryResult:
    channel: str
    accepted: bool
    provider_message_id: str | None = None
    error: str | None = None


class OtpDeliveryProvider(Protocol):
    async def send_otp(self, *, phone_number: str, otp: str, purpose: str) -> OtpDeliveryResult:
        """Dispatch an OTP to the given phone number."""
        ...


class LocalDevOtpProvider:
    """Development/test adapter; never sends real SMS."""

    async def send_otp(self, *, phone_number: str, otp: str, purpose: str) -> OtpDeliveryResult:
        logger.info("LocalDevOtpProvider generated %s OTP for %s", purpose, phone_number)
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


def get_otp_delivery_provider(settings: Settings) -> OtpDeliveryProvider:
    if settings.otp_provider == "exotel_sms":
        return ExotelSmsOtpProvider(settings)
    return LocalDevOtpProvider()

