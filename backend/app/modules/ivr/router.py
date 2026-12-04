import logging
import re
import time
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.mongo import get_db
from app.modules.ivr.audio_composer import (
    DEFAULT_DYNAMIC_AUDIO_DIR,
    PERSONALIZED_PROMPT_KEYS,
    cleanup_expired_dynamic_audio,
    compose_signed_dynamic_audio_url,
    verify_signed_dynamic_audio,
)
from app.modules.ivr.prompts import PROMPT_CATALOG, build_prompt_payload
from app.modules.ivr.state_machine import process_dtmf_step, start_or_resume_session
from app.modules.ivr.telephony import (
    ADAPTERS,
    ExotelAdapter,
    build_exotel_audio_urls,
    build_exotel_gather_config,
    build_exotel_switchcase_body,
)
from app.modules.ivr.voice_adapter import extract_listing_fields_from_transcript

router = APIRouter(prefix="/ivr", tags=["ivr"])
exotel_router = APIRouter(prefix="/ivr", tags=["ivr-exotel"])
exotel_logger = logging.getLogger("polamraksha.exotel")
TERMINAL_OUTCOME_PROMPTS = {
    "SELL_CREATED",
    "OFFER_APPROVED",
    "OFFER_REJECTED",
    "PRICE_UPDATED",
    "LISTING_CANCELLED",
    "NO_PENDING_OFFER",
    "NO_ACTIVE_LISTING",
    "AUCTION_STATUS",
    "PRODUCE_ACTIVE",
    "APPROVAL_PENDING",
    "PRODUCE_ALLOCATED",
    "PARTIALLY_ALLOCATED",
    "PRODUCE_COMPLETED",
    "HELP",
}


def _mask_phone_last4(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return f"******{digits[-4:]}" if len(digits) >= 4 else "[UNKNOWN]"


class StartIvrSessionRequest(BaseModel):
    caller_phone: str = Field(min_length=10, max_length=20)
    language: Literal["te", "en"] = "te"
    provider: Literal["BROWSER_SIMULATOR", "ASTERISK_SIP", "EXOTEL"] = "BROWSER_SIMULATOR"
    external_call_id: str | None = Field(default=None, max_length=128)


class DtmfInputRequest(BaseModel):
    digits: str = Field(min_length=1, max_length=32)
    webhook_id: str | None = Field(default=None, max_length=128)


class IvrPromptResponse(BaseModel):
    prompt_key: str
    language: str
    audio_url: str
    audio_available: bool
    transcript: str
    number_audio_tokens: list[str]


class IvrSessionResponse(BaseModel):
    session_id: uuid.UUID
    session_state: str
    language: str
    caller_phone: str
    retry_count: int
    draft: dict[str, Any]
    prompt: IvrPromptResponse


class VoiceExtractRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=1000)


class VoiceExtractResponse(BaseModel):
    available: bool
    transcript: str
    crop_code: str | None
    quantity_kg: float | None
    price_inr_per_kg: int | None
    urgency_option: str | None
    reason: str | None = None


@router.get("/prompts", summary="Get centralized Telugu/English IVR audio prompt catalog")
async def get_prompt_catalog() -> list[dict[str, str]]:
    return [
        {
            "key": spec.key,
            "te_transcript": spec.te_transcript,
            "en_transcript": spec.en_transcript,
            "audio_filename": spec.audio_filename,
        }
        for spec in PROMPT_CATALOG.values()
    ]


@router.get("/config", summary="Get public IVR calling number configuration")
async def get_ivr_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str | None]:
    return {
        "calling_number": settings.exotel_exophone,
        "app_name": "PolamRaksha IVR",
        "app_id": settings.exotel_app_id,
    }


@router.post(
    "/sessions",
    response_model=IvrSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start or resume an IVR session",
)
async def start_session(
    payload: StartIvrSessionRequest,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> IvrSessionResponse:
    session, prompt = await start_or_resume_session(
        db,
        caller_phone=payload.caller_phone,
        language=payload.language,
        provider=payload.provider,
        external_call_id=payload.external_call_id,
    )
    return IvrSessionResponse(
        session_id=session.id,
        session_state=session.session_state,
        language=session.language,
        caller_phone=session.caller_phone,
        retry_count=session.retry_count,
        draft=dict(session.draft_json),
        prompt=IvrPromptResponse(**prompt),
    )


@router.post(
    "/sessions/{session_id}/dtmf",
    response_model=IvrSessionResponse,
    summary="Process keypad DTMF input through the IVR state machine",
)
async def send_dtmf(
    session_id: uuid.UUID,
    payload: DtmfInputRequest,
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IvrSessionResponse:
    ip = request.client.host if request.client else None
    session, prompt = await process_dtmf_step(
        db,
        session_id=session_id,
        raw_digits=payload.digits,
        settings=settings,
        webhook_id=payload.webhook_id,
        ip_address=ip,
    )
    return IvrSessionResponse(
        session_id=session.id,
        session_state=session.session_state,
        language=session.language,
        caller_phone=session.caller_phone,
        retry_count=session.retry_count,
        draft=dict(session.draft_json),
        prompt=IvrPromptResponse(**prompt),
    )


@router.api_route(
    "/webhooks/{provider}",
    methods=["GET", "POST"],
    summary="Authenticated telephony provider webhook (Asterisk/SIP or Exotel GET/POST)",
)
async def provider_webhook(
    provider: str,
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_provider_signature: Annotated[str | None, Header()] = None,
    x_webhook_token: Annotated[str | None, Header()] = None,
    token: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    adapter = ADAPTERS.get(provider.upper())
    if adapter is None:
        raise AppError(
            code="unsupported_telephony_provider",
            message=f"Unsupported telephony provider: {provider}",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    raw_body = await request.body()
    supplied_token = token or x_webhook_token
    if isinstance(adapter, ExotelAdapter):
        verified = adapter.verify_signature(
            raw_body=raw_body,
            signature=x_provider_signature,
            secret=settings.ivr_webhook_secret,
            token=supplied_token,
        )
    else:
        verified = adapter.verify_signature(
            raw_body=raw_body,
            signature=x_provider_signature,
            secret=settings.ivr_webhook_secret,
        )
    if not verified:
        raise AppError(
            code="invalid_webhook_signature",
            message="Provider webhook authentication failed",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    payload: dict[str, Any] = dict(request.query_params)
    content_type = request.headers.get("content-type", "").lower()
    if raw_body:
        if "application/json" in content_type:
            body_json = await request.json()
            if isinstance(body_json, dict):
                payload.update(body_json)
        elif (
            "application/x-www-form-urlencoded" in content_type
            or "multipart/form-data" in content_type
        ):
            form_data = await request.form()
            payload.update({k: str(v) for k, v in form_data.items()})

    if (
        provider.upper() == "EXOTEL"
        and settings.exotel_account_sid
        and payload.get("AccountSid")
        and str(payload.get("AccountSid")) != settings.exotel_account_sid
    ):
        raise AppError(
            code="invalid_exotel_account_sid",
            message="Exotel AccountSid mismatch",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    event = adapter.parse_inbound_event(payload)
    session, prompt = await start_or_resume_session(
        db,
        caller_phone=event.caller_phone,
        language=event.language,
        provider=event.provider,
        external_call_id=event.external_call_id,
    )
    if event.digits:
        session, prompt = await process_dtmf_step(
            db,
            session_id=session.id,
            raw_digits=event.digits,
            settings=settings,
            webhook_id=event.webhook_id,
            ip_address=request.client.host if request.client else None,
        )
    return adapter.format_response(prompt, session.session_state)


@router.post(
    "/voice/extract",
    response_model=VoiceExtractResponse,
    summary="Extract structured listing fields from voice transcript for read-back",
)
async def extract_voice_fields(payload: VoiceExtractRequest) -> VoiceExtractResponse:
    res = extract_listing_fields_from_transcript(payload.transcript)
    return VoiceExtractResponse(
        available=res.available,
        transcript=res.transcript,
        crop_code=res.crop_code,
        quantity_kg=res.quantity_kg,
        price_inr_per_kg=res.price_inr_per_kg,
        urgency_option=res.urgency_option,
        reason=res.reason,
    )


async def _parse_exotel_request(
    request: Request, settings: Settings, token: str | None, x_webhook_token: str | None
) -> dict[str, Any]:
    adapter = ADAPTERS["EXOTEL"]
    assert isinstance(adapter, ExotelAdapter)
    raw_body = await request.body()
    supplied_token = token or x_webhook_token
    if not adapter.verify_signature(
        raw_body=raw_body,
        signature=request.headers.get("x-provider-signature"),
        secret=settings.ivr_webhook_secret,
        token=supplied_token,
    ):
        exotel_logger.warning(
            "Exotel webhook rejected: method=%s path=%s token_valid=False "
            "failure_reason=invalid_token http_status=401",
            request.method,
            request.url.path,
        )
        raise AppError(
            code="invalid_webhook_signature",
            message="Exotel webhook authentication failed",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    payload: dict[str, Any] = dict(request.query_params)
    content_type = request.headers.get("content-type", "").lower()
    if raw_body:
        if "application/json" in content_type:
            body_json = await request.json()
            if isinstance(body_json, dict):
                payload.update(body_json)
        elif (
            "application/x-www-form-urlencoded" in content_type
            or "multipart/form-data" in content_type
        ):
            form_data = await request.form()
            payload.update({k: str(v) for k, v in form_data.items()})

    if (
        settings.exotel_account_sid
        and payload.get("AccountSid")
        and str(payload.get("AccountSid")) != settings.exotel_account_sid
    ):
        exotel_logger.warning(
            "Exotel webhook rejected: method=%s path=%s token_valid=True "
            "account_sid_valid=False failure_reason=account_sid_mismatch http_status=403",
            request.method,
            request.url.path,
        )
        raise AppError(
            code="invalid_exotel_account_sid",
            message="Exotel AccountSid mismatch",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return payload


_SAFE_HOST_RE = re.compile(r"^[a-zA-Z0-9.-]+(?::\d{1,5})?$")


def _public_base_url(request: Request, settings: Settings | None = None) -> str:
    if settings is not None and settings.ivr_public_base_url:
        return settings.ivr_public_base_url.rstrip("/")
    proto = (
        (request.headers.get("x-forwarded-proto") or request.url.scheme or "https")
        .split(",")[0]
        .strip()
        .lower()
    )
    if proto not in {"http", "https"}:
        proto = "https"
    raw_host = (
        request.headers.get("x-forwarded-host")
        or request.headers.get("host")
        or request.url.netloc
    )
    host = raw_host.split(",")[0].strip()
    if not _SAFE_HOST_RE.match(host):
        raise AppError(
            code="invalid_host_header",
            message="Invalid Host or X-Forwarded-Host header",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    hostname = host.split(":", 1)[0].lower()
    if hostname not in {"localhost", "127.0.0.1", "testserver", "::1"}:
        proto = "https"
    return f"{proto}://{host}".rstrip("/")


@exotel_router.get(
    "/exotel/gather",
    summary="Read-only Exotel Gather applet dynamic configuration (no state mutation)",
)
async def exotel_gather_config(
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Query()] = None,
    x_webhook_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    payload = await _parse_exotel_request(request, settings, token, x_webhook_token)
    adapter = ADAPTERS["EXOTEL"]
    event = adapter.parse_inbound_event(payload)
    session, prompt = await start_or_resume_session(
        db,
        caller_phone=event.caller_phone,
        language=event.language,
        provider=event.provider,
        external_call_id=event.external_call_id or None,
    )
    return build_exotel_gather_config(
        prompt, session_state=session.session_state, base_url=_public_base_url(request, settings)
    )


@exotel_router.api_route(
    "/exotel/passthru",
    methods=["GET", "POST"],
    summary="Stateful Exotel Passthru handler (200 OK = Choice A Success, 302 = Choice B Failure)",
)
async def exotel_passthru(
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Query()] = None,
    x_webhook_token: Annotated[str | None, Header()] = None,
) -> Response:
    payload = await _parse_exotel_request(request, settings, token, x_webhook_token)
    adapter = ADAPTERS["EXOTEL"]
    event = adapter.parse_inbound_event(payload)
    if not event.external_call_id or not event.caller_phone:
        exotel_logger.warning(
            "Exotel passthru rejected malformed request: missing CallSid or caller "
            "validation_outcome=rejected failure_reason=missing_call_context http_status=400"
        )
        raise AppError(
            code="malformed_exotel_request",
            message="CallSid and caller phone number are required",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    t0 = time.perf_counter()
    session, prompt = await start_or_resume_session(
        db,
        caller_phone=event.caller_phone,
        language=event.language,
        provider=event.provider,
        external_call_id=event.external_call_id,
        defer_persist=bool(event.digits),
    )
    session_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    state_before = session.session_state
    retry_before = session.retry_count
    normalized_len = len(event.digits.rstrip("#"))
    had_hash = event.digits.endswith("#")

    exotel_logger.info(
        "Exotel passthru received: method=%s call_sid=%s caller=%s token_valid=True "
        "digits_length=%d had_hash_suffix=%s state_before=%s session_ms=%.1f",
        request.method,
        event.external_call_id,
        _mask_phone_last4(event.caller_phone),
        normalized_len,
        had_hash,
        state_before,
        session_ms,
    )

    if not event.digits:
        exotel_logger.warning(
            "Exotel passthru rejected empty digits: call_sid=%s caller=%s state_before=%s "
            "validation_outcome=rejected failure_reason=missing_digits http_status=302 "
            "total_ms=%.1f",
            event.external_call_id,
            _mask_phone_last4(event.caller_phone),
            state_before,
            round((time.perf_counter() - t0) * 1000.0, 1),
        )
        return Response(status_code=status.HTTP_302_FOUND, headers={"Location": "#failure"})

    t_step = time.perf_counter()
    try:
        session, prompt = await process_dtmf_step(
            db,
            session_id=session.id,
            raw_digits=event.digits,
            settings=settings,
            webhook_id=event.webhook_id,
            ip_address=request.client.host if request.client else None,
            session=session,
        )
    except AppError as exc:
        step_ms = round((time.perf_counter() - t_step) * 1000.0, 1)
        total_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        exotel_logger.warning(
            "Exotel passthru failed: call_sid=%s caller=%s state_before=%s state_after=%s "
            "pin_verified=False validation_outcome=rejected failure_reason=%s http_status=302 "
            "session_ms=%.1f step_ms=%.1f total_ms=%.1f",
            event.external_call_id,
            _mask_phone_last4(event.caller_phone),
            state_before,
            session.session_state,
            exc.code,
            session_ms,
            step_ms,
            total_ms,
        )
        return Response(status_code=status.HTTP_302_FOUND, headers={"Location": "#failure"})

    step_ms = round((time.perf_counter() - t_step) * 1000.0, 1)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    if session.session_state in {"EXPIRED", "HELP"} and not (
        state_before == "MAIN_MENU" and prompt.get("prompt_key") == "HELP"
    ):
        exotel_logger.warning(
            "Exotel passthru routed to failure: call_sid=%s caller=%s state_before=%s "
            "state_after=%s validation_outcome=rejected failure_reason=session_%s http_status=302 "
            "session_ms=%.1f step_ms=%.1f total_ms=%.1f",
            event.external_call_id,
            _mask_phone_last4(event.caller_phone),
            state_before,
            session.session_state,
            session.session_state.lower(),
            session_ms,
            step_ms,
            total_ms,
        )
        return Response(status_code=status.HTTP_302_FOUND, headers={"Location": "#failure"})

    if session.retry_count > retry_before or (
        state_before == "AUTH_PIN" and session.session_state == "AUTH_PIN"
    ):
        exotel_logger.warning(
            "Exotel passthru input rejected: call_sid=%s caller=%s digits_length=%d "
            "state_before=%s state_after=%s retry_count=%d "
            "validation_outcome=rejected failure_reason=invalid_input_for_state http_status=302 "
            "session_ms=%.1f step_ms=%.1f total_ms=%.1f",
            event.external_call_id,
            _mask_phone_last4(event.caller_phone),
            normalized_len,
            state_before,
            session.session_state,
            session.retry_count,
            session_ms,
            step_ms,
            total_ms,
        )
        return Response(status_code=status.HTTP_302_FOUND, headers={"Location": "#failure"})

    prompt_key = str(prompt.get("prompt_key") or session.session_state)
    route_select = (
        prompt_key if prompt_key in TERMINAL_OUTCOME_PROMPTS else session.session_state
    )
    pin_verified = state_before == "AUTH_PIN" and session.session_state == "MAIN_MENU"
    selected_crop_code = session.draft_json.get("crop_code")
    exotel_logger.info(
        "Exotel passthru succeeded: call_sid=%s caller=%s state_before=%s state_after=%s "
        "route_select=%s selected_crop=%s pin_verified=%s "
        "validation_outcome=accepted http_status=200 "
        "session_ms=%.1f step_ms=%.1f total_ms=%.1f",
        event.external_call_id,
        _mask_phone_last4(event.caller_phone),
        state_before,
        session.session_state,
        route_select,
        selected_crop_code or "N/A",
        pin_verified if state_before == "AUTH_PIN" else "N/A",
        session_ms,
        step_ms,
        total_ms,
    )
    return Response(
        content=build_exotel_switchcase_body(route_select),
        media_type="text/plain",
        status_code=status.HTTP_200_OK,
    )


@exotel_router.api_route(
    "/exotel/switchcase",
    methods=["GET", "POST"],
    summary="Read-only Exotel Switchcase state selector (text/plain JSON)",
)
async def exotel_switchcase(
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Query()] = None,
    x_webhook_token: Annotated[str | None, Header()] = None,
) -> Response:
    payload = await _parse_exotel_request(request, settings, token, x_webhook_token)
    adapter = ADAPTERS["EXOTEL"]
    event = adapter.parse_inbound_event(payload)
    session, _ = await start_or_resume_session(
        db,
        caller_phone=event.caller_phone,
        language=event.language,
        provider=event.provider,
        external_call_id=event.external_call_id or None,
    )
    return Response(
        content=build_exotel_switchcase_body(session.session_state),
        media_type="text/plain",
        status_code=status.HTTP_200_OK,
    )


@exotel_router.api_route(
    "/exotel/audio-prompt",
    methods=["GET", "HEAD"],
    summary="Dynamic Exotel Greeting audio URL list (text/plain, 1 URL per line)",
)
async def exotel_dynamic_audio_prompt(
    request: Request,
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Query()] = None,
    x_webhook_token: Annotated[str | None, Header()] = None,
) -> Response:
    payload = await _parse_exotel_request(request, settings, token, x_webhook_token)
    adapter = ADAPTERS["EXOTEL"]
    event = adapter.parse_inbound_event(payload)
    session, prompt = await start_or_resume_session(
        db,
        caller_phone=event.caller_phone,
        language=event.language,
        provider=event.provider,
        external_call_id=event.external_call_id or None,
    )
    last_prompt = session.draft_json.get("last_prompt")
    resolved_prompt = (
        last_prompt
        if isinstance(last_prompt, dict) and last_prompt.get("prompt_key")
        else prompt
    )
    prompt_key = str(resolved_prompt.get("prompt_key") or "")
    if prompt_key in PERSONALIZED_PROMPT_KEYS and session.user_id is None:
        resolved_prompt = build_prompt_payload(prompt_key="AUTH_PIN", language=session.language)
        prompt_key = "AUTH_PIN"

    base_url = _public_base_url(request, settings)
    composed = (
        compose_signed_dynamic_audio_url(
            resolved_prompt,
            session_id=str(session.id),
            base_url=base_url,
            secret=settings.ivr_webhook_secret,
        )
        if settings.ivr_dynamic_audio_enabled
        and prompt_key in PERSONALIZED_PROMPT_KEYS
        and session.user_id is not None
        else None
    )
    if composed is not None:
        signed_url, used_clips = composed
        urls = [signed_url]
        files_summary = f"dynamic:{len(used_clips)}_clips"
    else:
        urls = build_exotel_audio_urls(resolved_prompt, base_url=base_url)
        files_summary = ",".join(u.rsplit("/", 1)[-1] for u in urls)

    body = "\n".join(urls)
    content_length = str(len(body.encode("utf-8")))
    exotel_logger.info(
        "Exotel dynamic audio-prompt: method=%s call_sid=%s caller_last4=%s "
        "session_state=%s prompt_key=%s url_count=%d files=%s http_status=200",
        request.method,
        event.external_call_id,
        _mask_phone_last4(event.caller_phone),
        session.session_state,
        prompt_key,
        len(urls),
        files_summary,
    )
    return Response(
        content="" if request.method == "HEAD" else body,
        status_code=status.HTTP_200_OK,
        headers={
            "Content-Type": "text/plain",
            "Content-Length": content_length,
        },
    )


@exotel_router.api_route(
    "/exotel/dynamic-audio/{clip_id}.wav",
    methods=["GET", "HEAD"],
    summary="Serve short-lived signed personalized 8kHz mono 16-bit PCM WAV",
)
async def serve_signed_dynamic_audio(
    clip_id: str,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    sid: Annotated[str, Query()] = "",
    exp: Annotated[int, Query()] = 0,
    sig: Annotated[str, Query()] = "",
) -> Response:
    cleanup_expired_dynamic_audio()
    if not clip_id.isalnum() or len(clip_id) > 64:
        raise AppError(
            code="invalid_audio_path",
            message="Invalid dynamic audio clip id",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not verify_signed_dynamic_audio(
        clip_id=clip_id,
        session_id=sid,
        exp=exp,
        sig=sig,
        secret=settings.ivr_webhook_secret,
    ):
        raise AppError(
            code="invalid_audio_signature",
            message="Dynamic audio URL expired or invalid",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    target = (DEFAULT_DYNAMIC_AUDIO_DIR / f"{clip_id}.wav").resolve()
    if not str(target).startswith(str(DEFAULT_DYNAMIC_AUDIO_DIR.resolve())) or not target.exists():
        raise AppError(
            code="audio_not_found",
            message="Dynamic audio clip not found or expired",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    headers = {
        "Content-Length": str(target.stat().st_size),
        "Cache-Control": "no-store",
    }
    if request.method == "HEAD":
        return Response(
            status_code=status.HTTP_200_OK,
            media_type="audio/wav",
            headers=headers,
        )
    return FileResponse(target, media_type="audio/wav", headers=headers)


@exotel_router.api_route(
    "/audio/{lang}/{filename}",
    methods=["GET", "HEAD"],
    summary="Serve 8kHz mono 16-bit PCM Telugu/English WAV audio for Exotel",
)
async def serve_ivr_audio(lang: str, filename: str, request: Request) -> Response:
    if (
        lang not in {"te", "en"}
        or "/" in filename
        or "\\" in filename
        or not filename.endswith(".wav")
    ):
        raise AppError(
            code="invalid_audio_path",
            message="Invalid audio path",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    audio_dir = (
        Path(__file__).resolve().parents[4] / "frontend" / "public" / "audio" / lang
    ).resolve()
    target = (audio_dir / filename).resolve()
    if not str(target).startswith(str(audio_dir)) or not target.exists():
        raise AppError(
            code="audio_not_found",
            message="Audio prompt file not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if request.method == "HEAD":
        return Response(
            status_code=status.HTTP_200_OK,
            media_type="audio/wav",
            headers={"Content-Length": str(target.stat().st_size)},
        )
    return FileResponse(target, media_type="audio/wav")
