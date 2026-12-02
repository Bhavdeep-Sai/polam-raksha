"""Tests for Message Central VerifyNow SMS OTP integration and hybrid demo fallback."""

from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_secret
from app.db import collections
from app.modules.auth.otp_provider import MessageCentralOtpProvider
from app.modules.auth.phone_utils import normalize_indian_phone, to_national_10_digits
from app.modules.users.models import PhoneOtpChallenge, User, UserRole
from app.shared.time import utc_now


class _FakeAsyncClient:
    """Minimal httpx.AsyncClient mock that routes requests to a handler function."""

    def __init__(self, handler: Any, **kwargs: Any) -> None:
        self._handler = handler

    async def __aenter__(self) -> "_FakeAsyncClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return await self._handler("GET", url, kwargs)

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return await self._handler("POST", url, kwargs)


def _mc_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "app_env": "test",
        "jwt_secret_key": "test-secret-key-at-least-32-characters-long",
        "ivr_webhook_secret": "test-ivr-webhook-secret-1234",
        "otp_provider": "message_central",
        "message_central_base_url": "https://cpaas.messagecentral.com",
        "message_central_customer_id": "C-TEST123",
        "message_central_password": "test-password",
        "message_central_auth_token": None,
        "message_central_country_code": "91",
        "otp_length": 6,
        "otp_expiry_seconds": 60,
        "otp_resend_cooldown_seconds": 60,
        "otp_max_attempts": 5,
        "otp_demo_fallback_enabled": False,
        "otp_demo_allowed_numbers": "",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_phone_normalization_indian_formats() -> None:
    assert normalize_indian_phone("9010512346") == "+919010512346"
    assert normalize_indian_phone("09010512346") == "+919010512346"
    assert normalize_indian_phone("919010512346") == "+919010512346"
    assert normalize_indian_phone("+91 90105-12346") == "+919010512346"
    assert to_national_10_digits("+919010512346") == "9010512346"

    with pytest.raises(ValueError):
        normalize_indian_phone("12345")


def test_production_rejects_demo_fallback_without_allowed_numbers() -> None:
    with pytest.raises(ValueError, match="OTP_DEMO_ALLOWED_NUMBERS"):
        Settings(
            app_env="production",
            jwt_secret_key="prod-secret-key-at-least-32-characters-long",
            ivr_webhook_secret="prod-ivr-webhook-secret-1234",
            cookie_secure=True,
            cors_origins=["https://polam-raksha-nine.vercel.app"],
            otp_provider="message_central",
            otp_demo_fallback_enabled=True,
            otp_demo_allowed_numbers="",
        )


def test_message_central_real_sms_send_and_verify_registration(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    MessageCentralOtpProvider.clear_token_cache()
    cfg = _mc_settings()
    client.app.dependency_overrides[get_settings] = lambda: cfg  # type: ignore[attr-defined]

    async def handler(method: str, url: str, kwargs: dict[str, Any]) -> httpx.Response:
        if "/auth/v1/authentication/token" in url:
            return httpx.Response(200, json={"status": 200, "token": "mc-jwt-token"})
        if "/verification/v3/send" in url:
            assert kwargs["headers"]["authToken"] == "mc-jwt-token"
            assert kwargs["params"]["mobileNumber"] == "9876543210"
            assert kwargs["params"]["countryCode"] == "91"
            assert kwargs["params"]["flowType"] == "SMS"
            return httpx.Response(
                200,
                json={
                    "responseCode": 200,
                    "message": "SUCCESS",
                    "data": {"verificationId": "ver-12345", "timeout": "60"},
                },
            )
        if "/verification/v3/validateOtp" in url:
            code = kwargs["params"]["code"]
            if code == "654321":
                return httpx.Response(
                    200,
                    json={
                        "responseCode": 200,
                        "message": "SUCCESS",
                        "data": {
                            "verificationId": "ver-12345",
                            "verificationStatus": "VERIFICATION_COMPLETED",
                        },
                    },
                )
            return httpx.Response(
                200,
                json={"responseCode": 702, "message": "WRONG_OTP_PROVIDED", "data": {}},
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(
        "app.modules.auth.otp_provider.httpx.AsyncClient",
        lambda **kw: _FakeAsyncClient(handler, **kw),
    )

    try:
        # Mode A: Send real SMS OTP — never expose OTP in response
        res_otp = client.post(
            "/api/v1/auth/otp/request",
            json={"phone_number": "9876543210", "purpose": "REGISTER"},
        )
        assert res_otp.status_code == 200
        body = res_otp.json()
        assert body["auth_mode"] == "real_sms"
        assert body["is_demo_mode"] is False
        assert body["dev_otp_preview"] is None
        assert body["demo_otp_preview"] is None

        # Wrong OTP rejected (702 WRONG_OTP_PROVIDED -> 401 invalid_otp)
        res_bad = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Real SMS Farmer",
                "role": "FARMER",
                "phone_number": "9876543210",
                "pin": "4321",
                "otp": "111111",
            },
        )
        assert res_bad.status_code == 401
        assert res_bad.json()["error"]["code"] == "invalid_otp"

        # Correct OTP succeeds with VERIFICATION_COMPLETED
        res_ok = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Real SMS Farmer",
                "role": "FARMER",
                "phone_number": "+919876543210",
                "pin": "4321",
                "otp": "654321",
                "village": "Tenali",
                "district": "Guntur",
            },
        )
        assert res_ok.status_code == 201
        assert res_ok.json()["is_phone_verified"] is True

        # Single-use: reusing same OTP fails with otp_already_used
        res_reuse = client.post(
            "/api/v1/auth/otp/verify",
            json={"phone_number": "9876543210", "otp": "654321", "purpose": "REGISTER"},
        )
        assert res_reuse.status_code == 400
        assert res_reuse.json()["error"]["code"] == "otp_already_used"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_validate_otp_requires_verification_completed_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    MessageCentralOtpProvider.clear_token_cache()
    cfg = _mc_settings(message_central_auth_token="static-token")
    provider = MessageCentralOtpProvider(cfg)

    async def handler(method: str, url: str, kwargs: dict[str, Any]) -> httpx.Response:
        # HTTP 200 + responseCode 200, but NOT VERIFICATION_COMPLETED
        return httpx.Response(
            200,
            json={
                "responseCode": 200,
                "message": "SUCCESS",
                "data": {"verificationStatus": "PENDING"},
            },
        )

    monkeypatch.setattr(
        "app.modules.auth.otp_provider.httpx.AsyncClient",
        lambda **kw: _FakeAsyncClient(handler, **kw),
    )

    res = await provider.verify_otp(
        phone_number="+919876543210", verification_id="ver-1", code="123456"
    )
    assert res.verified is False


def test_exhausted_credits_mode_b_demo_vs_mode_c_genuine(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    MessageCentralOtpProvider.clear_token_cache()
    demo_phone = "+919000000111"
    genuine_phone = "+919888877777"

    cfg = _mc_settings(
        message_central_auth_token="static-token",
        otp_demo_fallback_enabled=True,
        otp_demo_allowed_numbers=demo_phone,
    )
    client.app.dependency_overrides[get_settings] = lambda: cfg  # type: ignore[attr-defined]

    async def exhausted_handler(method: str, url: str, kwargs: dict[str, Any]) -> httpx.Response:
        return httpx.Response(
            200,
            json={"responseCode": 800, "message": "Insufficient account balance", "data": {}},
        )

    monkeypatch.setattr(
        "app.modules.auth.otp_provider.httpx.AsyncClient",
        lambda **kw: _FakeAsyncClient(exhausted_handler, **kw),
    )

    try:
        # Mode B: Authorized synthetic demo number gets isolated Demo OTP Mode
        res_demo = client.post(
            "/api/v1/auth/otp/request",
            json={"phone_number": demo_phone, "purpose": "REGISTER"},
        )
        assert res_demo.status_code == 200
        demo_body = res_demo.json()
        assert demo_body["auth_mode"] == "demo_fallback"
        assert demo_body["is_demo_mode"] is True
        assert demo_body["demo_otp_preview"] is not None
        assert len(demo_body["demo_otp_preview"]) == 6

        # Mode C: Genuine number gets 503 Service Unavailable — never screen-displayed OTP
        res_real = client.post(
            "/api/v1/auth/otp/request",
            json={"phone_number": genuine_phone, "purpose": "REGISTER"},
        )
        assert res_real.status_code == 503
        assert res_real.json()["error"]["code"] == "otp_delivery_unavailable"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_code_800_without_balance_message_does_not_trigger_demo_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    MessageCentralOtpProvider.clear_token_cache()
    cfg = _mc_settings(message_central_auth_token="static-token")
    provider = MessageCentralOtpProvider(cfg)

    async def handler(method: str, url: str, kwargs: dict[str, Any]) -> httpx.Response:
        return httpx.Response(
            200,
            json={"responseCode": 800, "message": "MAXIMUM_LIMIT_REACHED", "data": {}},
        )

    monkeypatch.setattr(
        "app.modules.auth.otp_provider.httpx.AsyncClient",
        lambda **kw: _FakeAsyncClient(handler, **kw),
    )

    res = await provider.send_otp(phone_number="+919000000111", otp="", purpose="REGISTER")
    assert res.accepted is False
    assert res.credits_exhausted is False
    assert res.provider_code == 800


def test_resend_cooldown_and_max_attempts_and_expiry(client: TestClient) -> None:
    import asyncio

    from app.core.config import get_settings
    from app.db.mongo import get_database

    # Enable cooldown enforcement by using development env in settings override
    cfg = _mc_settings(
        app_env="development",
        otp_provider="local_dev",
        otp_resend_cooldown_seconds=60,
    )
    client.app.dependency_overrides[get_settings] = lambda: cfg  # type: ignore[attr-defined]

    phone = "+919777766666"
    try:
        r1 = client.post(
            "/api/v1/auth/otp/request",
            json={"phone_number": phone, "purpose": "REGISTER"},
        )
        assert r1.status_code == 200
        otp_code = r1.json()["dev_otp_preview"]

        # Second request within 60s hits cooldown
        r2 = client.post(
            "/api/v1/auth/otp/request",
            json={"phone_number": phone, "purpose": "REGISTER"},
        )
        assert r2.status_code == 429
        assert r2.json()["error"]["code"] == "otp_cooldown_active"

        # 5 wrong attempts lock out the challenge
        for _ in range(5):
            bad = client.post(
                "/api/v1/auth/otp/verify",
                json={"phone_number": phone, "otp": "000000", "purpose": "REGISTER"},
            )
            assert bad.status_code == 401

        locked = client.post(
            "/api/v1/auth/otp/verify",
            json={"phone_number": phone, "otp": otp_code, "purpose": "REGISTER"},
        )
        assert locked.status_code == 429
        assert locked.json()["error"]["code"] == "otp_attempts_exceeded"

        # Insert an expired challenge and confirm 400 otp_expired
        expired_phone = "+919777755555"
        expired_challenge = PhoneOtpChallenge(
            phone_number=expired_phone,
            purpose="REGISTER",
            otp_hash=hash_secret("123456"),
            delivery_channel="local_dev",
            attempts=0,
            expires_at=utc_now() - timedelta(seconds=10),
        )
        asyncio.run(
            get_database()[collections.PHONE_OTP_CHALLENGES].insert_one(
                expired_challenge.to_mongo()
            )
        )
        exp_res = client.post(
            "/api/v1/auth/otp/verify",
            json={"phone_number": expired_phone, "otp": "123456", "purpose": "REGISTER"},
        )
        assert exp_res.status_code == 400
        assert exp_res.json()["error"]["code"] == "otp_expired"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_pin_login_still_works_when_sms_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from app.core.config import get_settings
    from app.db.mongo import get_database

    phone = "+919666655555"
    user = User(
        phone_number=phone,
        full_name="Existing Farmer",
        role=UserRole.FARMER,
        pin_hash=hash_secret("4321"),
        is_phone_verified=True,
    )
    asyncio.run(get_database()[collections.USERS].insert_one(user.to_mongo()))

    cfg = _mc_settings(message_central_auth_token="bad-token")
    client.app.dependency_overrides[get_settings] = lambda: cfg  # type: ignore[attr-defined]

    async def fail_handler(method: str, url: str, kwargs: dict[str, Any]) -> httpx.Response:
        raise httpx.ConnectError("Network down")

    monkeypatch.setattr(
        "app.modules.auth.otp_provider.httpx.AsyncClient",
        lambda **kw: _FakeAsyncClient(fail_handler, **kw),
    )

    try:
        # SMS OTP fails cleanly with 503
        otp_res = client.post(
            "/api/v1/auth/otp/request",
            json={"phone_number": phone, "purpose": "VERIFY_PHONE"},
        )
        assert otp_res.status_code == 503

        # Existing PIN login (Mode C) continues working
        login_res = client.post(
            "/api/v1/auth/pin-login",
            json={"phone_number": phone, "pin": "4321"},
        )
        assert login_res.status_code == 200
        assert "access_token" in login_res.json()
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]
