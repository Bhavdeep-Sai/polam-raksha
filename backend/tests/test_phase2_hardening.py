"""Phase 2 security, OTP provider, PIN reset, deactivation, EXIF photo, and notification tests."""

import asyncio
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.logging import mask_sensitive_text
from app.core.security import create_access_token
from app.db import collections
from app.db.mongo import get_database
from app.modules.listings.storage import sanitize_image_bytes
from app.modules.users.models import User


def test_production_config_rejects_weak_secrets_and_localhost() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            cookie_secure=True,
            ivr_webhook_secret="strong-ivr-secret-override-1234",
            cors_origins=["https://app.polamraksha.in"],
        )

    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(
            app_env="production",
            jwt_secret_key="prod-secret-override-at-least-32-chars",
            ivr_webhook_secret="strong-ivr-secret-override-1234",
            cookie_secure=False,
            cors_origins=["https://app.polamraksha.in"],
        )

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            jwt_secret_key="prod-secret-override-at-least-32-chars",
            ivr_webhook_secret="strong-ivr-secret-override-1234",
            cookie_secure=True,
            cors_origins=["http://localhost:5173"],
        )


def test_sensitive_data_masking_in_logs() -> None:
    raw = 'User +919876543210 sent {"otp": "123456", "pin": "9999"} Bearer eyJhbGci.abc.def'
    masked = mask_sensitive_text(raw)
    assert "987654" not in masked
    assert "3210" in masked
    assert "123456" not in masked
    assert "9999" not in masked
    assert "eyJhbGci" not in masked


def test_jpeg_exif_gps_stripping_and_magic_byte_validation() -> None:
    # Minimal JPEG with APP1 EXIF segment containing fake GPS tag + SOS
    fake_jpeg = (
        b"\xff\xd8"
        b"\xff\xe1\x00\x10Exif\x00\x00GPS_LAT_16.4"
        b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\xff\xd9"
    )
    cleaned, mime, ext = sanitize_image_bytes(fake_jpeg)
    assert mime == "image/jpeg"
    assert ext == "jpg"
    assert b"Exif" not in cleaned
    assert b"GPS_LAT" not in cleaned
    assert cleaned.startswith(b"\xff\xd8")
    assert cleaned.endswith(b"\xff\xd9")

    with pytest.raises(Exception):
        sanitize_image_bytes(b"#!/bin/sh\nrm -rf /\n")


def test_pin_reset_single_use_otp_and_account_deactivation(client: TestClient) -> None:
    phone = f"+9199{uuid.uuid4().int % 100000000:08d}"
    otp_reg = client.post("/api/v1/auth/otp/request", json={"phone_number": phone, "purpose": "REGISTER"})
    assert otp_reg.status_code == 200
    reg_code = otp_reg.json()["dev_otp_preview"]

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Hardening Farmer",
            "role": "FARMER",
            "phone_number": phone,
            "pin": "1234",
            "otp": reg_code,
            "preferred_language": "te",
            "village": "Tenali",
            "district": "Guntur",
            "exact_pickup_address": "Plot 9, Tenali",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]

    # Request RESET_PIN OTP
    otp_reset = client.post(
        "/api/v1/auth/otp/request", json={"phone_number": phone, "purpose": "RESET_PIN"}
    )
    assert otp_reset.status_code == 200
    reset_code = otp_reset.json()["dev_otp_preview"]

    res_reset = client.post(
        "/api/v1/auth/pin-reset",
        json={"phone_number": phone, "otp": reset_code, "new_pin": "5678"},
    )
    assert res_reset.status_code == 200

    # Single-use enforcement: reusing same RESET_PIN OTP fails
    res_reuse = client.post(
        "/api/v1/auth/pin-reset",
        json={"phone_number": phone, "otp": reset_code, "new_pin": "9999"},
    )
    assert res_reuse.status_code == 400

    # Login with new PIN works
    login = client.post("/api/v1/auth/pin-login", json={"phone_number": phone, "pin": "5678"})
    assert login.status_code == 200
    token = login.json()["access_token"]

    # Photo upload + fetch + delete
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    up = client.post(
        "/api/v1/listings/photos",
        files={"file": ("crop.png", fake_png, "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert up.status_code == 201
    photo_url = up.json()["url"]
    fetched = client.get(photo_url)
    assert fetched.status_code == 200
    assert fetched.headers["x-content-type-options"] == "nosniff"
    deleted = client.delete(photo_url, headers={"Authorization": f"Bearer {token}"})
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    # Consent-based deactivation & PII anonymization
    deact = client.post(
        "/api/v1/auth/deactivate",
        json={"pin": "5678", "consent_confirmed": True, "anonymize_personal_data": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert deact.status_code == 200
    assert deact.json()["anonymized"] is True

    async def _check_anon() -> User | None:
        db = get_database()
        doc = await db[collections.USERS].find_one({"_id": user_id})
        return User.from_mongo(doc)

    anon_user = asyncio.run(_check_anon())
    assert anon_user is not None
    assert anon_user.is_active is False
    assert anon_user.phone_number != phone
    assert anon_user.full_name.startswith("Deactivated User")

