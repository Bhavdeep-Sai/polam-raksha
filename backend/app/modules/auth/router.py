import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response, status
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_mongo_rate_limit
from app.core.security import generate_opaque_token
from app.db.mongo import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import (
    DeactivateAccountRequest,
    LogoutResponse,
    OtpRequestPayload,
    OtpRequestResponse,
    OtpVerifyPayload,
    OtpVerifyResponse,
    PinLoginRequest,
    PinResetRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.modules.auth.service import (
    authenticate_pin,
    deactivate_account,
    register_user,
    request_phone_otp,
    reset_pin_with_otp,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_phone_otp,
)
from app.modules.users.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "polam_refresh_token"
CSRF_COOKIE_NAME = "polam_csrf_token"


def _set_auth_cookies(response: Response, raw_refresh: str, settings: Settings) -> None:
    max_age = settings.jwt_refresh_token_expire_days * 86400
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path=f"{settings.api_v1_prefix}/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=generate_opaque_token(),
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path=f"{settings.api_v1_prefix}/auth",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path=f"{settings.api_v1_prefix}/auth")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path=f"{settings.api_v1_prefix}/auth")


def _verify_csrf_for_cookie(
    cookie_token: str | None,
    csrf_cookie: str | None,
    csrf_header: str | None,
) -> None:
    if cookie_token is None:
        return
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise AppError(
            code="csrf_validation_failed",
            message="CSRF token missing or invalid for cookie-authenticated request",
            status_code=status.HTTP_403_FORBIDDEN,
        )


@router.post(
    "/otp/request",
    response_model=OtpRequestResponse,
    summary="Request a 6-digit phone OTP for registration or verification",
)
async def otp_request(
    payload: OtpRequestPayload,
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OtpRequestResponse:
    ip = request.client.host if request.client else None
    return await request_phone_otp(db, payload=payload, settings=settings, ip_address=ip)


@router.post(
    "/otp/verify",
    response_model=OtpVerifyResponse,
    summary="Verify a 6-digit phone OTP",
)
async def otp_verify(
    payload: OtpVerifyPayload,
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OtpVerifyResponse:
    ip = request.client.host if request.client else None
    return await verify_phone_otp(db, payload=payload, settings=settings, ip_address=ip)


@router.post(
    "/register",
    response_model=UserSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new farmer or buyer account using phone number, OTP, and PIN",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserSummary:
    ip = request.client.host if request.client else None
    return await register_user(db, payload=payload, settings=settings, ip_address=ip)


@router.post(
    "/pin-login",
    response_model=TokenResponse,
    summary="Authenticate user with phone number and 4-6 digit PIN",
)
async def pin_login(
    payload: PinLoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ip = request.client.host if request.client else None
    token_response, raw_refresh = await authenticate_pin(
        db,
        phone_number=payload.phone_number,
        pin=payload.pin,
        settings=settings,
        ip_address=ip,
    )
    _set_auth_cookies(response, raw_refresh, settings)
    return token_response


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token and issue a new access token",
)
async def refresh(
    request: Request,
    response: Response,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: RefreshRequest | None = None,
    polam_refresh_token: Annotated[str | None, Cookie()] = None,
    polam_csrf_token: Annotated[str | None, Cookie()] = None,
    x_csrf_token: Annotated[str | None, Header()] = None,
) -> TokenResponse:
    if polam_refresh_token is not None:
        _verify_csrf_for_cookie(polam_refresh_token, polam_csrf_token, x_csrf_token)
        raw_token = polam_refresh_token
    elif payload and payload.refresh_token:
        raw_token = payload.refresh_token
    else:
        raise AppError(
            code="missing_refresh_token",
            message="Refresh token was not provided",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    ip = request.client.host if request.client else None
    token_response, new_raw_refresh = await rotate_refresh_token(
        db,
        raw_refresh_token=raw_token,
        settings=settings,
        ip_address=ip,
    )
    _set_auth_cookies(response, new_raw_refresh, settings)
    return token_response


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Revoke refresh token and clear auth cookies",
)
async def logout(
    request: Request,
    response: Response,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: RefreshRequest | None = None,
    polam_refresh_token: Annotated[str | None, Cookie()] = None,
    polam_csrf_token: Annotated[str | None, Cookie()] = None,
    x_csrf_token: Annotated[str | None, Header()] = None,
) -> LogoutResponse:
    if polam_refresh_token is not None:
        _verify_csrf_for_cookie(polam_refresh_token, polam_csrf_token, x_csrf_token)
        raw_token: str | None = polam_refresh_token
    else:
        raw_token = payload.refresh_token if payload else None

    ip = request.client.host if request.client else None
    await revoke_refresh_token(db, raw_refresh_token=raw_token, ip_address=ip)
    _clear_auth_cookies(response, settings)
    return LogoutResponse()


@router.get(
    "/me",
    response_model=UserSummary,
    summary="Get the currently authenticated user",
)
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserSummary:
    return UserSummary(
        id=current_user.id,
        full_name=current_user.full_name,
        phone_number=current_user.phone_number,
        is_phone_verified=current_user.is_phone_verified,
        role=current_user.role,
        preferred_language=current_user.preferred_language,
        is_active=current_user.is_active,
    )


@router.post(
    "/pin-reset",
    response_model=UserSummary,
    summary="Reset login PIN using a verified RESET_PIN OTP challenge",
)
async def pin_reset(
    payload: PinResetRequest,
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserSummary:
    ip = request.client.host if request.client else None
    await enforce_mongo_rate_limit(
        db, key=f"pin_reset:phone:{payload.phone_number}", max_requests=5, window_seconds=600
    )
    return await reset_pin_with_otp(db, payload=payload, settings=settings, ip_address=ip)


@router.post(
    "/deactivate",
    summary="Consent-based account deactivation and optional PII anonymization",
)
async def deactivate(
    payload: DeactivateAccountRequest,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ip = request.client.host if request.client else None
    result = await deactivate_account(
        db, current_user=current_user, payload=payload, ip_address=ip
    )
    _clear_auth_cookies(response, settings)
    return result
