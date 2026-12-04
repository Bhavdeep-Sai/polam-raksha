import secrets
import uuid
from datetime import UTC, timedelta
from typing import Any

from fastapi import status
from pymongo import DESCENDING
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_mongo_rate_limit
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_secret,
    hash_token,
    verify_secret,
)
from app.db import collections
from app.db.mongo import run_in_transaction
from app.modules.auth.otp_provider import (
    MessageCentralOtpProvider,
    get_otp_delivery_provider,
)
from app.modules.auth.phone_utils import normalize_indian_phone
from app.modules.auth.schemas import (
    DeactivateAccountRequest,
    OtpRequestPayload,
    OtpRequestResponse,
    OtpVerifyPayload,
    OtpVerifyResponse,
    PinResetRequest,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.modules.system.models import AuditEvent
from app.modules.users.models import (
    BuyerProfile,
    FarmerProfile,
    PhoneOtpChallenge,
    RefreshToken,
    User,
    UserRole,
)
from app.shared.time import utc_now

OTP_EXPIRY_SECONDS = 300
OTP_MAX_ATTEMPTS = 5


async def record_audit_event(
    db: AsyncDatabase[dict[str, Any]],
    *,
    actor_user_id: uuid.UUID | None,
    acting_as_farmer_id: uuid.UUID | None = None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
    session: AsyncClientSession | None = None,
) -> AuditEvent:
    """Append an immutable audit event in MongoDB."""
    event = AuditEvent(
        actor_user_id=actor_user_id,
        acting_as_farmer_id=acting_as_farmer_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=metadata or {},
        ip_address=ip_address,
    )
    await db[collections.AUDIT_EVENTS].insert_one(event.to_mongo(), session=session)
    return event


def _to_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        full_name=user.full_name,
        phone_number=user.phone_number,
        is_phone_verified=user.is_phone_verified,
        role=user.role,
        preferred_language=user.preferred_language,
        is_active=user.is_active,
    )


async def _issue_tokens(
    db: AsyncDatabase[dict[str, Any]],
    *,
    user: User,
    settings: Settings,
    family_id: uuid.UUID | None = None,
    session: AsyncClientSession | None = None,
) -> tuple[TokenResponse, str, RefreshToken]:
    access_token, expires_in = create_access_token(
        user_id=user.id,
        role=user.role,
        settings=settings,
    )
    raw_refresh = generate_opaque_token()
    refresh_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=family_id or uuid.uuid4(),
        expires_at=utc_now() + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    await db[collections.REFRESH_TOKENS].insert_one(refresh_record.to_mongo(), session=session)

    return (
        TokenResponse(
            access_token=access_token,
            expires_in_seconds=expires_in,
            user=_to_user_summary(user),
        ),
        raw_refresh,
        refresh_record,
    )


def _normalize_phone_or_422(raw_phone: str) -> str:
    try:
        return normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise AppError(
            code="invalid_phone_number",
            message=str(exc),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc


def _generate_numeric_otp(length: int) -> str:
    upper = 10**length
    lower = 10 ** (length - 1)
    return str(secrets.randbelow(upper - lower) + lower)


async def request_phone_otp(
    db: AsyncDatabase[dict[str, Any]],
    *,
    payload: OtpRequestPayload,
    settings: Settings,
    ip_address: str | None = None,
) -> OtpRequestResponse:
    """Request an OTP via real SMS (Mode A) or isolated demo fallback (Mode B)."""
    now = utc_now()
    normalized_phone = _normalize_phone_or_422(payload.phone_number)

    await enforce_mongo_rate_limit(
        db,
        key=f"otp_req:phone:{normalized_phone}",
        max_requests=settings.otp_per_phone_max_requests,
        window_seconds=600,
        now=now,
    )
    if ip_address:
        await enforce_mongo_rate_limit(
            db,
            key=f"otp_req:ip:{ip_address}",
            max_requests=settings.otp_per_ip_max_requests,
            window_seconds=600,
            now=now,
        )

    latest_doc = await db[collections.PHONE_OTP_CHALLENGES].find_one(
        {"phone_number": normalized_phone, "purpose": payload.purpose},
        sort=[("created_at", DESCENDING)],
    )
    if latest_doc is not None:
        created_at = latest_doc["created_at"]
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        cooldown_until = created_at + timedelta(seconds=settings.otp_resend_cooldown_seconds)
        if now < cooldown_until and settings.app_env != "test":
            remaining_seconds = max(1, int((cooldown_until - now).total_seconds()))
            raise AppError(
                code="otp_cooldown_active",
                message=f"Please wait {remaining_seconds}s before requesting another OTP.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

    is_prod = settings.app_env == "production"
    is_allowed_demo_identity = (
        settings.otp_demo_fallback_enabled
        and normalized_phone in settings.demo_allowed_numbers_set
    )

    if settings.otp_provider in ("message_central", "exotel_sms"):
        await enforce_mongo_rate_limit(
            db,
            key="otp_sms:daily",
            max_requests=settings.otp_daily_sms_limit,
            window_seconds=86400,
            now=now,
        )
        local_otp_for_exotel = _generate_numeric_otp(settings.otp_length)
        provider = get_otp_delivery_provider(settings)
        delivery = await provider.send_otp(
            phone_number=normalized_phone,
            otp=local_otp_for_exotel,
            purpose=payload.purpose,
        )

        if delivery.accepted:
            expiry_sec = max(settings.otp_expiry_seconds, delivery.timeout_seconds or 0)
            channel_name = (
                "message_central"
                if settings.otp_provider == "message_central"
                else "exotel_sms"
            )
            secret_material = (
                f"mc:{delivery.verification_id}"
                if channel_name == "message_central"
                else local_otp_for_exotel
            )
            challenge = PhoneOtpChallenge(
                phone_number=normalized_phone,
                purpose=payload.purpose,
                otp_hash=hash_secret(secret_material),
                delivery_channel=channel_name,
                verification_id=delivery.verification_id,
                is_demo_fallback=False,
                attempts=0,
                expires_at=now + timedelta(seconds=expiry_sec),
            )
            await db[collections.PHONE_OTP_CHALLENGES].insert_one(challenge.to_mongo())
            await record_audit_event(
                db,
                actor_user_id=None,
                action="PHONE_OTP_REQUESTED",
                resource_type="phone_otp",
                resource_id=normalized_phone,
                metadata={
                    "purpose": payload.purpose,
                    "channel": channel_name,
                    "reused": delivery.reused,
                    "accepted": True,
                },
                ip_address=ip_address,
            )
            return OtpRequestResponse(
                phone_number=normalized_phone,
                purpose=payload.purpose,
                expires_in_seconds=expiry_sec,
                delivery_channel="sms_provider",
                auth_mode="real_sms",
                is_demo_mode=False,
                demo_otp_preview=None,
                dev_otp_preview=None,
                cooldown_seconds=settings.otp_resend_cooldown_seconds,
                message="OTP sent via SMS to your mobile number.",
            )

        # Provider failed — Mode B (Isolated Demo OTP Fallback) ONLY when credits exhausted
        # AND the phone is explicitly configured as an isolated synthetic demo identity.
        if delivery.credits_exhausted and is_allowed_demo_identity:
            demo_otp = _generate_numeric_otp(settings.otp_length)
            challenge = PhoneOtpChallenge(
                phone_number=normalized_phone,
                purpose=payload.purpose,
                otp_hash=hash_secret(demo_otp),
                delivery_channel="demo_fallback",
                verification_id=None,
                is_demo_fallback=True,
                attempts=0,
                expires_at=now + timedelta(seconds=settings.otp_expiry_seconds),
            )
            await db[collections.PHONE_OTP_CHALLENGES].insert_one(challenge.to_mongo())
            await record_audit_event(
                db,
                actor_user_id=None,
                action="PHONE_OTP_DEMO_FALLBACK_USED",
                resource_type="phone_otp",
                resource_id=normalized_phone,
                metadata={"purpose": payload.purpose, "reason": "sms_credits_exhausted"},
                ip_address=ip_address,
            )
            return OtpRequestResponse(
                phone_number=normalized_phone,
                purpose=payload.purpose,
                expires_in_seconds=settings.otp_expiry_seconds,
                delivery_channel="demo_fallback",
                auth_mode="demo_fallback",
                is_demo_mode=True,
                demo_otp_preview=demo_otp,
                dev_otp_preview=None,
                cooldown_seconds=settings.otp_resend_cooldown_seconds,
                message="Demo OTP Mode active (SMS credits exhausted for demo identity).",
            )

        # Mode C: Genuine account during SMS unavailability — never bypass or show OTP
        raise AppError(
            code="otp_delivery_unavailable",
            message=(
                "SMS OTP delivery is temporarily unavailable. "
                "Existing users can sign in using Phone + PIN."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    # Local dev / test / explicit isolated demo without SMS provider
    if is_prod and not is_allowed_demo_identity:
        raise AppError(
            code="otp_delivery_unavailable",
            message=(
                "SMS OTP service is temporarily unavailable. "
                "Existing users can sign in using Phone + PIN."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    otp_code = _generate_numeric_otp(settings.otp_length)
    is_demo_mode = is_allowed_demo_identity and is_prod
    challenge = PhoneOtpChallenge(
        phone_number=normalized_phone,
        purpose=payload.purpose,
        otp_hash=hash_secret(otp_code),
        delivery_channel="demo_fallback" if is_demo_mode else "local_dev",
        verification_id=None,
        is_demo_fallback=is_demo_mode,
        attempts=0,
        expires_at=now + timedelta(seconds=settings.otp_expiry_seconds),
    )
    await db[collections.PHONE_OTP_CHALLENGES].insert_one(challenge.to_mongo())
    await record_audit_event(
        db,
        actor_user_id=None,
        action="PHONE_OTP_REQUESTED",
        resource_type="phone_otp",
        resource_id=normalized_phone,
        metadata={
            "purpose": payload.purpose,
            "channel": challenge.delivery_channel,
            "accepted": True,
        },
        ip_address=ip_address,
    )
    return OtpRequestResponse(
        phone_number=normalized_phone,
        purpose=payload.purpose,
        expires_in_seconds=settings.otp_expiry_seconds,
        delivery_channel="demo_fallback" if is_demo_mode else "local_dev_preview",
        auth_mode="demo_fallback" if is_demo_mode else "local_dev",
        is_demo_mode=is_demo_mode,
        demo_otp_preview=otp_code if is_demo_mode else None,
        dev_otp_preview=None if is_prod else otp_code,
        cooldown_seconds=settings.otp_resend_cooldown_seconds,
        message=(
            "Demo OTP Mode active."
            if is_demo_mode
            else "Local development OTP generated."
        ),
    )


async def _verify_otp_challenge(
    db: AsyncDatabase[dict[str, Any]],
    *,
    phone_number: str,
    otp: str,
    purpose: str,
    settings: Settings,
    consume: bool = False,
    session: AsyncClientSession | None = None,
) -> PhoneOtpChallenge:
    now = utc_now()
    challenge_doc = await db[collections.PHONE_OTP_CHALLENGES].find_one(
        {"phone_number": phone_number, "purpose": purpose},
        sort=[("created_at", DESCENDING)],
        session=session,
    )
    challenge = PhoneOtpChallenge.from_mongo(challenge_doc)
    if challenge is None:
        raise AppError(
            code="otp_not_found",
            message="No OTP challenge found for this phone number. Please request a new OTP.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    expires_at = (
        challenge.expires_at.replace(tzinfo=UTC)
        if challenge.expires_at.tzinfo is None
        else challenge.expires_at
    )
    if expires_at <= now:
        raise AppError(
            code="otp_expired",
            message="OTP has expired. Please request a new OTP.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if challenge.attempts >= settings.otp_max_attempts:
        raise AppError(
            code="otp_attempts_exceeded",
            message="Too many failed OTP attempts. Please request a new OTP.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    if challenge.consumed_at is not None:
        raise AppError(
            code="otp_already_used",
            message="This OTP has already been used. Please request a new OTP.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if challenge.delivery_channel == "message_central" and challenge.verification_id:
        provider = MessageCentralOtpProvider(settings)
        res = await provider.verify_otp(
            phone_number=phone_number,
            verification_id=challenge.verification_id,
            code=otp,
        )
        if not res.verified:
            if res.error_code == "invalid_otp":
                await db[collections.PHONE_OTP_CHALLENGES].update_one(
                    {"_id": str(challenge.id)},
                    {"$inc": {"attempts": 1}},
                )
                raise AppError(
                    code="invalid_otp",
                    message=res.error_message or "Invalid OTP code",
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )
            if res.error_code == "otp_expired":
                raise AppError(
                    code="otp_expired",
                    message=res.error_message or "OTP has expired. Please request a new OTP.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            if res.error_code == "otp_already_used":
                raise AppError(
                    code="otp_already_used",
                    message=res.error_message or "This OTP has already been used.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            if res.error_code == "otp_attempts_exceeded":
                raise AppError(
                    code="otp_attempts_exceeded",
                    message=res.error_message or "Too many failed OTP attempts.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            if res.error_code == "otp_service_unavailable":
                raise AppError(
                    code="otp_service_unavailable",
                    message=(
                        res.error_message
                        or "SMS verification service temporarily unreachable."
                    ),
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            raise AppError(
                code=res.error_code or "otp_verification_failed",
                message=res.error_message or "OTP verification failed",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    else:
        if not verify_secret(otp, challenge.otp_hash):
            await db[collections.PHONE_OTP_CHALLENGES].update_one(
                {"_id": str(challenge.id)},
                {"$inc": {"attempts": 1}},
            )
            raise AppError(
                code="invalid_otp",
                message="Invalid OTP code",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

    updates: dict[str, Any] = {}
    if challenge.verified_at is None:
        updates["verified_at"] = now
        challenge.verified_at = now
    if consume and challenge.consumed_at is None:
        updates["consumed_at"] = now
        challenge.consumed_at = now
    if updates:
        await db[collections.PHONE_OTP_CHALLENGES].update_one(
            {"_id": str(challenge.id)},
            {"$set": updates},
            session=session,
        )
    return challenge


async def verify_phone_otp(
    db: AsyncDatabase[dict[str, Any]],
    *,
    payload: OtpVerifyPayload,
    settings: Settings,
    ip_address: str | None = None,
) -> OtpVerifyResponse:
    """Verify a 6-digit phone OTP challenge and mark matching user as phone-verified."""
    normalized_phone = _normalize_phone_or_422(payload.phone_number)
    challenge = await _verify_otp_challenge(
        db,
        phone_number=normalized_phone,
        otp=payload.otp,
        purpose=payload.purpose,
        settings=settings,
        consume=True,
    )
    user_doc = await db[collections.USERS].find_one({"phone_number": normalized_phone})
    user = User.from_mongo(user_doc)
    # Mode C invariant: never mark a genuine user's phone verified via demo fallback
    allow_verify_flag = not challenge.is_demo_fallback or (
        normalized_phone in settings.demo_allowed_numbers_set
    )
    is_verified_now = bool(user.is_phone_verified) if user is not None else False
    if user is not None and allow_verify_flag:
        await db[collections.USERS].update_one(
            {"_id": str(user.id)},
            {"$set": {"is_phone_verified": True, "updated_at": utc_now()}},
        )
        is_verified_now = True

    await record_audit_event(
        db,
        actor_user_id=user.id if user else None,
        action="PHONE_OTP_VERIFIED",
        resource_type="phone_otp",
        resource_id=normalized_phone,
        metadata={
            "purpose": payload.purpose,
            "channel": challenge.delivery_channel,
            "is_demo_fallback": challenge.is_demo_fallback,
        },
        ip_address=ip_address,
    )
    return OtpVerifyResponse(
        phone_number=normalized_phone,
        purpose=payload.purpose,
        verified=True,
        is_phone_verified=is_verified_now if user is not None else allow_verify_flag,
    )


async def register_user(
    db: AsyncDatabase[dict[str, Any]],
    *,
    payload: RegisterRequest,
    settings: Settings,
    ip_address: str | None = None,
) -> UserSummary:
    """Register a new FARMER or BUYER using phone number, OTP verification, and Argon2 PIN."""
    normalized_phone = _normalize_phone_or_422(payload.phone_number)

    async def _txn(session: AsyncClientSession) -> User:
        existing_phone = await db[collections.USERS].find_one(
            {"phone_number": normalized_phone},
            {"_id": 1},
            session=session,
        )
        if existing_phone is not None:
            raise AppError(
                code="phone_already_registered",
                message="An account with this phone number already exists",
                status_code=status.HTTP_409_CONFLICT,
            )

        challenge = await _verify_otp_challenge(
            db,
            phone_number=normalized_phone,
            otp=payload.otp,
            purpose="REGISTER",
            settings=settings,
            consume=True,
            session=session,
        )

        user = User(
            email=None,
            phone_number=normalized_phone,
            full_name=payload.full_name,
            preferred_language=payload.preferred_language,
            role=payload.role,
            password_hash=None,
            pin_hash=hash_secret(payload.pin),
            is_active=payload.role != UserRole.OPERATOR,
            operator_approval_status="PENDING" if payload.role == UserRole.OPERATOR else None,
            is_phone_verified=not challenge.is_demo_fallback,
        )
        await db[collections.USERS].insert_one(user.to_mongo(), session=session)

        if payload.role == UserRole.FARMER:
            profile = FarmerProfile(
                user_id=user.id,
                village=payload.village or "Unspecified",
                mandal=payload.mandal or "Unspecified",
                district=payload.district or "Unspecified",
                exact_pickup_address=payload.exact_pickup_address or "Pending verification",
            )
            await db[collections.FARMER_PROFILES].insert_one(profile.to_mongo(), session=session)
        elif payload.role == UserRole.BUYER:
            buyer_profile = BuyerProfile(
                user_id=user.id,
                business_name=payload.business_name or payload.full_name,
                buyer_type=payload.buyer_type or "wholesaler",
                district=payload.district or "Unspecified",
            )
            await db[collections.BUYER_PROFILES].insert_one(
                buyer_profile.to_mongo(), session=session
            )

        await record_audit_event(
            db,
            actor_user_id=user.id,
            action="USER_REGISTERED",
            resource_type="user",
            resource_id=str(user.id),
            metadata={
                "role": user.role.value,
                "auth_method": "phone_otp_pin",
                "pending_admin_approval": payload.role == UserRole.OPERATOR,
            },
            ip_address=ip_address,
            session=session,
        )
        return user

    try:
        user = await run_in_transaction(db, _txn)
    except DuplicateKeyError as exc:
        raise AppError(
            code="phone_already_registered",
            message="An account with this phone number already exists",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc

    return _to_user_summary(user)


async def authenticate_pin_user(
    db: AsyncDatabase[dict[str, Any]],
    *,
    phone_number: str,
    pin: str,
    settings: Settings,
    ip_address: str | None = None,
) -> User:
    """Authenticate a keypad-phone user via phone_number + Argon2 PIN with lockout."""
    cleaned = phone_number.strip().replace(" ", "").replace("-", "")
    candidates = [phone_number, cleaned]
    if cleaned.startswith("+91") and len(cleaned) == 13:
        local10 = cleaned[3:]
        candidates.extend([local10, f"0{local10}", f"91{local10}"])
    elif cleaned.startswith("91") and len(cleaned) == 12:
        local10 = cleaned[2:]
        candidates.extend([f"+91{local10}", local10, f"0{local10}"])
    elif cleaned.startswith("0") and len(cleaned) == 11:
        local10 = cleaned[1:]
        candidates.extend([f"+91{local10}", local10])
    elif len(cleaned) == 10 and cleaned.isdigit():
        candidates.extend([f"+91{cleaned}", f"0{cleaned}"])
    candidates = list(dict.fromkeys(candidates))
    user_doc = await db[collections.USERS].find_one({"phone_number": {"$in": candidates}})
    user = User.from_mongo(user_doc)
    now = utc_now()

    if user is None or not user.pin_hash:
        raise AppError(
            code="invalid_pin_credentials",
            message="Invalid phone number or PIN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user.pin_locked_until is not None:
        locked_until = user.pin_locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=now.tzinfo)
        if locked_until > now:
            raise AppError(
                code="pin_locked",
                message="Too many failed PIN attempts. Please try again later.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

    if not verify_secret(pin, user.pin_hash):
        new_attempts = user.failed_pin_attempts + 1
        lock_until = (
            now + timedelta(minutes=settings.pin_lockout_minutes)
            if new_attempts >= settings.pin_max_failed_attempts
            else user.pin_locked_until
        )
        await db[collections.USERS].update_one(
            {"_id": str(user.id)},
            {
                "$set": {
                    "failed_pin_attempts": new_attempts,
                    "pin_locked_until": lock_until,
                    "updated_at": now,
                }
            },
        )
        await record_audit_event(
            db,
            actor_user_id=user.id,
            action="AUTH_PIN_FAILED",
            resource_type="user",
            resource_id=str(user.id),
            metadata={"failed_attempts": new_attempts},
            ip_address=ip_address,
        )
        raise AppError(
            code="invalid_pin_credentials",
            message="Invalid phone number or PIN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        if user.role == UserRole.OPERATOR:
            if user.operator_approval_status == "REJECTED":
                raise AppError(
                    code="operator_registration_rejected",
                    message="Your operator registration was rejected by an administrator.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            raise AppError(
                code="operator_pending_approval",
                message="Your operator account is pending admin approval.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        raise AppError(
            code="invalid_pin_credentials",
            message="Invalid phone number or PIN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user.failed_pin_attempts > 0 or user.pin_locked_until is not None:
        await db[collections.USERS].update_one(
            {"_id": str(user.id)},
            {
                "$set": {
                    "failed_pin_attempts": 0,
                    "pin_locked_until": None,
                    "updated_at": now,
                }
            },
        )
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="AUTH_LOGIN_PIN",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    return user


async def authenticate_pin(
    db: AsyncDatabase[dict[str, Any]],
    *,
    phone_number: str,
    pin: str,
    settings: Settings,
    ip_address: str | None = None,
) -> tuple[TokenResponse, str]:
    """Authenticate a keypad-phone user via phone_number + Argon2 PIN and issue tokens."""
    user = await authenticate_pin_user(
        db,
        phone_number=phone_number,
        pin=pin,
        settings=settings,
        ip_address=ip_address,
    )
    token_response, raw_refresh, _ = await _issue_tokens(db, user=user, settings=settings)
    return token_response, raw_refresh


async def rotate_refresh_token(
    db: AsyncDatabase[dict[str, Any]],
    *,
    raw_refresh_token: str,
    settings: Settings,
    ip_address: str | None = None,
) -> tuple[TokenResponse, str]:
    """Validate and rotate a refresh token; revoke entire family on token reuse."""
    token_digest = hash_token(raw_refresh_token)
    existing_doc = await db[collections.REFRESH_TOKENS].find_one({"token_hash": token_digest})
    existing = RefreshToken.from_mongo(existing_doc)
    now = utc_now()

    if existing is None:
        raise AppError(
            code="invalid_refresh_token",
            message="Refresh token is invalid",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if existing.revoked_at is not None:
        await db[collections.REFRESH_TOKENS].update_many(
            {"family_id": str(existing.family_id), "revoked_at": None},
            {"$set": {"revoked_at": now}},
        )
        await record_audit_event(
            db,
            actor_user_id=existing.user_id,
            action="REFRESH_TOKEN_REUSE_DETECTED",
            resource_type="refresh_token",
            resource_id=str(existing.id),
            ip_address=ip_address,
        )
        raise AppError(
            code="refresh_token_reused",
            message="Refresh token has already been used or revoked",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    expires_at = existing.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at <= now:
        await db[collections.REFRESH_TOKENS].update_one(
            {"_id": str(existing.id)},
            {"$set": {"revoked_at": now}},
        )
        raise AppError(
            code="refresh_token_expired",
            message="Refresh token has expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user_doc = await db[collections.USERS].find_one({"_id": str(existing.user_id)})
    user = User.from_mongo(user_doc)
    if user is None or not user.is_active:
        raise AppError(
            code="inactive_or_missing_user",
            message="User account is inactive or missing",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    async def _txn(session: AsyncClientSession) -> tuple[TokenResponse, str]:
        token_response, new_raw_refresh, new_record = await _issue_tokens(
            db,
            user=user,
            settings=settings,
            family_id=existing.family_id,
            session=session,
        )
        await db[collections.REFRESH_TOKENS].update_one(
            {"_id": str(existing.id)},
            {"$set": {"revoked_at": now, "replaced_by_id": str(new_record.id)}},
            session=session,
        )
        return token_response, new_raw_refresh

    return await run_in_transaction(db, _txn)


async def revoke_refresh_token(
    db: AsyncDatabase[dict[str, Any]],
    *,
    raw_refresh_token: str | None,
    ip_address: str | None = None,
) -> None:
    """Revoke a refresh token on logout."""
    if not raw_refresh_token:
        return

    token_digest = hash_token(raw_refresh_token)
    existing_doc = await db[collections.REFRESH_TOKENS].find_one(
        {"token_hash": token_digest, "revoked_at": None}
    )
    existing = RefreshToken.from_mongo(existing_doc)
    if existing is not None:
        await db[collections.REFRESH_TOKENS].update_one(
            {"_id": str(existing.id)},
            {"$set": {"revoked_at": utc_now()}},
        )
        await record_audit_event(
            db,
            actor_user_id=existing.user_id,
            action="AUTH_LOGOUT",
            resource_type="user",
            resource_id=str(existing.user_id),
            ip_address=ip_address,
        )


async def reset_pin_with_otp(
    db: AsyncDatabase[dict[str, Any]],
    *,
    payload: PinResetRequest,
    settings: Settings,
    ip_address: str | None = None,
) -> UserSummary:
    """Reset a user's login PIN after verifying a single-use RESET_PIN OTP challenge."""
    now = utc_now()
    normalized_phone = _normalize_phone_or_422(payload.phone_number)
    challenge = await _verify_otp_challenge(
        db,
        phone_number=normalized_phone,
        otp=payload.otp,
        purpose="RESET_PIN",
        settings=settings,
        consume=True,
    )
    user_doc = await db[collections.USERS].find_one({"phone_number": normalized_phone})
    user = User.from_mongo(user_doc)
    if user is None or not user.is_active:
        raise AppError(
            code="user_not_found",
            message="Active account not found for this phone number",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    await db[collections.USERS].update_one(
        {"_id": str(user.id)},
        {
            "$set": {
                "pin_hash": hash_secret(payload.new_pin),
                "pin_failed_attempts": 0,
                "pin_locked_until": None,
                "is_phone_verified": (
                    True if not challenge.is_demo_fallback else user.is_phone_verified
                ),
                "updated_at": now,
            }
        },
    )
    await db[collections.REFRESH_TOKENS].update_many(
        {"user_id": str(user.id), "revoked_at": None},
        {"$set": {"revoked_at": now}},
    )
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="USER_PIN_RESET",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    updated_doc = await db[collections.USERS].find_one({"_id": str(user.id)})
    updated = User.from_mongo(updated_doc) or user
    return _to_user_summary(updated)


async def deactivate_account(
    db: AsyncDatabase[dict[str, Any]],
    *,
    current_user: User,
    payload: DeactivateAccountRequest,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Consent-based account deactivation with optional PII anonymization."""
    if not payload.consent_confirmed:
        raise AppError(
            code="consent_required",
            message="Explicit consent is required to deactivate your account",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if not current_user.pin_hash or not verify_secret(payload.pin, current_user.pin_hash):
        raise AppError(
            code="invalid_pin",
            message="Invalid PIN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = utc_now()
    user_updates: dict[str, Any] = {"is_active": False, "updated_at": now}
    if payload.anonymize_personal_data:
        user_updates["full_name"] = f"Deactivated User {current_user.id.hex[:6]}"
        user_updates["phone_number"] = f"anon-{current_user.id.hex[:12]}"
        user_updates["email"] = None
        await db[collections.FARMER_PROFILES].update_one(
            {"user_id": str(current_user.id)},
            {"$set": {"exact_pickup_address": "[ANONYMIZED]"}},
        )

    await db[collections.USERS].update_one({"_id": str(current_user.id)}, {"$set": user_updates})
    await db[collections.REFRESH_TOKENS].update_many(
        {"user_id": str(current_user.id), "revoked_at": None},
        {"$set": {"revoked_at": now}},
    )
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="USER_ACCOUNT_DEACTIVATED",
        resource_type="user",
        resource_id=str(current_user.id),
        metadata={"anonymize_personal_data": payload.anonymize_personal_data},
        ip_address=ip_address,
    )
    return {"deactivated": True, "anonymized": payload.anonymize_personal_data}
