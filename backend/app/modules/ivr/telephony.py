import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


def normalize_indian_phone(raw: str) -> str:
    """Normalize Exotel caller numbers (098..., 98..., +9198...) to +91XXXXXXXXXX."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 11 and digits.startswith("0"):
        return f"+91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return raw.strip()


def resolve_exotel_audio_url(
    *, base_url: str, lang: str, filename: str, audio_root: Path | None = None
) -> str:
    """Return public HTTPS WAV URL, falling back to an existing 8kHz WAV if unrecorded."""
    root = audio_root or (
        Path(__file__).resolve().parents[4] / "frontend" / "public" / "audio"
    )
    lang_dir = "te" if lang.startswith("te") else "en"
    candidate = root / lang_dir / filename
    if candidate.exists():
        return f"{base_url.rstrip('/')}/api/v1/ivr/audio/{lang_dir}/{filename}"
    fallback = "menu.wav" if (root / lang_dir / "menu.wav").exists() else "welcome.wav"
    return f"{base_url.rstrip('/')}/api/v1/ivr/audio/{lang_dir}/{fallback}"


def build_exotel_gather_config(
    prompt_payload: dict[str, Any],
    *,
    session_state: str,
    base_url: str,
) -> dict[str, Any]:
    """Build documented Exotel Gather Applet JSON schema using Telugu 8kHz WAV audio."""
    lang = str(prompt_payload.get("language") or "te")
    audio_rel = str(prompt_payload.get("audio_url") or "/audio/te/menu.wav")
    filename = audio_rel.rsplit("/", 1)[-1]
    primary_url = resolve_exotel_audio_url(base_url=base_url, lang=lang, filename=filename)
    repeat_url = resolve_exotel_audio_url(
        base_url=base_url, lang=lang, filename="invalid_input.wav"
    )

    if session_state == "AUTH_PIN":
        max_digits, finish_key = 6, "#"
    elif session_state in {"SELL_ENTER_QUANTITY", "SELL_ENTER_PRICE"}:
        max_digits, finish_key = 5, "#"
    else:
        max_digits, finish_key = 1, ""

    return {
        "gather_prompt": {"audio_url": primary_url},
        "max_input_digits": max_digits,
        "finish_on_key": finish_key,
        "input_timeout": 10,
        "repeat_menu": 2,
        "repeat_gather_prompt": {"audio_url": repeat_url},
    }


def build_exotel_switchcase_body(session_state: str) -> str:
    """Return documented Exotel Switchcase plain-text JSON selection."""
    return json.dumps({"select": session_state})


def build_exotel_audio_urls(prompt_payload: dict[str, Any], *, base_url: str) -> list[str]:
    """Return one-per-line WAV URLs for Exotel dynamic Greeting/Audio URL playback."""
    lang = "te" if str(prompt_payload.get("language") or "te").startswith("te") else "en"
    audio_rel = str(prompt_payload.get("audio_url") or f"/audio/{lang}/menu.wav")
    filename = audio_rel.rsplit("/", 1)[-1]
    urls = [resolve_exotel_audio_url(base_url=base_url, lang=lang, filename=filename)]
    root = Path(__file__).resolve().parents[4] / "frontend" / "public" / "audio" / lang
    params = prompt_payload.get("params") or {}
    crop_code = str(params.get("crop_code") or "").strip().lower()
    if crop_code:
        crop_file = f"crop_{crop_code}.wav"
        if (root / crop_file).exists():
            urls.append(f"{base_url.rstrip('/')}/api/v1/ivr/audio/{lang}/{crop_file}")
    for tok in prompt_payload.get("number_audio_tokens") or []:
        tok_file = f"num_{tok}.wav"
        if (root / tok_file).exists():
            urls.append(f"{base_url.rstrip('/')}/api/v1/ivr/audio/{lang}/{tok_file}")
    return urls


@dataclass(frozen=True)
class NormalizedTelephonyEvent:
    provider: str
    external_call_id: str
    webhook_id: str
    caller_phone: str
    digits: str
    language: str = "te"


class TelephonyProviderAdapter(Protocol):
    """Provider interface for telephony channels (Browser Simulator, Asterisk/SIP, Exotel)."""

    provider_name: str

    def verify_signature(
        self, *, raw_body: bytes, signature: str | None, secret: str
    ) -> bool: ...

    def parse_inbound_event(self, payload: dict[str, Any]) -> NormalizedTelephonyEvent: ...

    def format_response(
        self, prompt_payload: dict[str, Any], session_state: str
    ) -> dict[str, Any]: ...


class BrowserSimulatorAdapter:
    provider_name = "BROWSER_SIMULATOR"

    def verify_signature(
        self, *, raw_body: bytes, signature: str | None, secret: str
    ) -> bool:
        return True

    def parse_inbound_event(self, payload: dict[str, Any]) -> NormalizedTelephonyEvent:
        return NormalizedTelephonyEvent(
            provider=self.provider_name,
            external_call_id=str(payload["call_id"]),
            webhook_id=str(payload["webhook_id"]),
            caller_phone=str(payload["caller_phone"]),
            digits=str(payload.get("digits", "")),
            language=str(payload.get("language", "te")),
        )

    def format_response(
        self, prompt_payload: dict[str, Any], session_state: str
    ) -> dict[str, Any]:
        return {"session_state": session_state, "prompt": prompt_payload}


class AsteriskSipAdapter:
    """Documented local Asterisk/ARI webhook adapter with HMAC-SHA256 verification."""

    provider_name = "ASTERISK_SIP"

    def verify_signature(
        self, *, raw_body: bytes, signature: str | None, secret: str
    ) -> bool:
        if not signature or not secret:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)

    def parse_inbound_event(self, payload: dict[str, Any]) -> NormalizedTelephonyEvent:
        return NormalizedTelephonyEvent(
            provider=self.provider_name,
            external_call_id=str(payload["channel_id"]),
            webhook_id=str(payload["event_id"]),
            caller_phone=str(payload["caller_number"]),
            digits=str(payload.get("dtmf_digit", "")),
            language=str(payload.get("language", "te")),
        )

    def format_response(
        self, prompt_payload: dict[str, Any], session_state: str
    ) -> dict[str, Any]:
        return {
            "asterisk_action": "PLAY_AND_GATHER"
            if session_state not in {"COMPLETED", "EXPIRED"}
            else "HANGUP",
            "audio_file": prompt_payload.get("audio_url"),
            "transcript": prompt_payload.get("transcript"),
        }


class ExotelAdapter:
    """Documented Exotel Passthru & Gather webhook adapter (GET query params, form, or JSON)."""

    provider_name = "EXOTEL"

    def verify_signature(
        self, *, raw_body: bytes, signature: str | None, secret: str, token: str | None = None
    ) -> bool:
        if not secret:
            return False
        if signature:
            expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
            if hmac.compare_digest(expected, signature):
                return True
        if token and hmac.compare_digest(token, secret):
            return True
        return False

    def parse_inbound_event(self, payload: dict[str, Any]) -> NormalizedTelephonyEvent:
        call_sid = str(payload.get("CallSid") or payload.get("call_sid") or "")
        raw_caller = str(payload.get("From") or payload.get("CallFrom") or "")
        caller = normalize_indian_phone(raw_caller)
        raw_digits = (
            str(payload.get("digits") or payload.get("Digits") or "")
            .strip()
            .strip('"')
            .strip("'")
            .strip()
        )
        curr_time = str(payload.get("CurrentTime") or "")
        webhook_id = str(
            payload.get("EventId")
            or f"{call_sid}:{curr_time}:{raw_digits}"
        )
        return NormalizedTelephonyEvent(
            provider=self.provider_name,
            external_call_id=call_sid,
            webhook_id=webhook_id,
            caller_phone=caller,
            digits=raw_digits,
            language=str(payload.get("CustomField") or "te"),
        )

    def format_response(
        self, prompt_payload: dict[str, Any], session_state: str
    ) -> dict[str, Any]:
        return {
            "exotel_action": "gather"
            if session_state not in {"COMPLETED", "EXPIRED"}
            else "hangup",
            "session_state": session_state,
            "prompt_key": prompt_payload.get("prompt_key"),
            "audio_url": prompt_payload.get("audio_url"),
            "say": prompt_payload.get("transcript"),
        }


ADAPTERS: dict[str, TelephonyProviderAdapter] = {
    "BROWSER_SIMULATOR": BrowserSimulatorAdapter(),
    "ASTERISK_SIP": AsteriskSipAdapter(),
    "EXOTEL": ExotelAdapter(),
}
