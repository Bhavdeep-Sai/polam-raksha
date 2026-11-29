"""Dynamic Telugu WAV composition & short-lived signed URL service for Exotel IVR.

Composes complete 8000 Hz, mono, 16-bit PCM WAV announcements from locally cached
Telugu label, crop, status, and number clips in <5ms with zero live-call external
TTS dependencies. Composed personalized recordings are stored in a private temporary
directory, served only via short-lived HMAC-SHA256 signed URLs bound to the IVR
session, and automatically cleaned up after expiry.
"""

from __future__ import annotations

import hashlib
import hmac
import pathlib
import tempfile
import time
import uuid
import wave
from typing import Any

DYNAMIC_AUDIO_TTL_SECONDS = 180
DEFAULT_DYNAMIC_AUDIO_DIR = pathlib.Path(tempfile.gettempdir()) / "polamraksha_ivr_dynamic"
DEFAULT_TE_AUDIO_DIR = (
    pathlib.Path(__file__).resolve().parents[4] / "frontend" / "public" / "audio" / "te"
)

PERSONALIZED_PROMPT_KEYS = frozenset(
    {
        "AUCTION_STATUS",
        "STATUS_SELECT_LISTING",
        "OFFER_SELECT",
        "OFFER_APPROVAL",
        "PRICE_SELECT_LISTING",
        "PRICE_CONFIRM",
        "CANCEL_SELECT_LISTING",
        "CANCEL_CONFIRM",
        "SELL_CONFIRM",
    }
)


def _int_to_telugu_clips(n: int) -> list[str]:
    """Convert non-negative integer to ordered Telugu number WAV filenames."""
    if n < 0:
        n = abs(n)
    if n < 100:
        return [f"num_{n}.wav"]

    clips: list[str] = []
    if n >= 100_000:
        lakhs = n // 100_000
        clips.extend(_int_to_telugu_clips(lakhs))
        clips.append("num_100000.wav")
        n %= 100_000
    if n >= 1000:
        thousands = n // 1000
        if thousands > 1:
            clips.extend(_int_to_telugu_clips(thousands))
        clips.append("num_1000.wav")
        n %= 1000
    if n >= 100:
        hundreds = (n // 100) * 100
        clips.append(f"num_{hundreds}.wav")
        n %= 100
    if n > 0:
        clips.append(f"num_{n}.wav")
    return clips


def compose_number_clips(value: int | float) -> list[str]:
    """Convert integer or decimal numeric value to Telugu spoken number WAV filenames."""
    if isinstance(value, int) or float(value).is_integer():
        return _int_to_telugu_clips(int(round(float(value))))

    formatted = f"{float(value):.2f}".rstrip("0").rstrip(".")
    whole_str, _, frac_str = formatted.partition(".")
    clips = _int_to_telugu_clips(int(whole_str))
    if frac_str:
        clips.append("num_point.wav")
        clips.extend(_int_to_telugu_clips(int(frac_str)))
    return clips


def _deadline_clips(remaining_minutes: int | None) -> list[str]:
    if remaining_minutes is None:
        return []
    if remaining_minutes <= 0:
        return ["lbl_deadline.wav", "lbl_deadline_expired.wav"]
    if remaining_minutes >= 60:
        hours = remaining_minutes // 60
        return ["lbl_deadline.wav", *compose_number_clips(hours), "lbl_hours_left.wav"]
    return ["lbl_deadline.wav", *compose_number_clips(remaining_minutes), "lbl_minutes_left.wav"]


def _auction_status_clip(status_value: str) -> str:
    norm = status_value.strip().lower()
    mapping = {
        "open": "status_auction_open.wav",
        "active": "status_auction_active.wav",
        "closed": "status_auction_closed.wav",
        "allocated": "status_auction_allocated.wav",
        "partially_allocated": "status_auction_partially_allocated.wav",
        "completed": "status_auction_completed.wav",
        "cancelled": "status_auction_cancelled.wav",
    }
    return mapping.get(norm, "status_auction_active.wav")


def _order_status_clip(status_value: str | None) -> str:
    if not status_value:
        return "status_order_none.wav"
    norm = status_value.strip().lower()
    mapping = {
        "pending_buyer_confirmation": "status_order_pending.wav",
        "pending": "status_order_pending.wav",
        "confirmed": "status_order_confirmed.wav",
        "collected": "status_order_collected.wav",
        "completed": "status_order_collected.wav",
        "cancelled": "status_order_cancelled.wav",
    }
    return mapping.get(norm, "status_order_pending.wav")


def _crop_clip(crop_code: str | None) -> list[str]:
    code = (crop_code or "").strip().lower()
    return [f"crop_{code}.wav"] if code else []


def compose_prompt_sequence(prompt_payload: dict[str, Any]) -> list[str]:
    """Build ordered Telugu WAV clip filenames for a personalized IVR prompt."""
    key = str(prompt_payload.get("prompt_key") or "")
    params: dict[str, Any] = dict(prompt_payload.get("params") or {})
    seq: list[str] = []

    if key == "AUCTION_STATUS":
        if not params.get("crop_code") and "available_kg" not in params:
            return []
        seq.extend(["lbl_crop.wav", *_crop_clip(params.get("crop_code"))])
        seq.extend(
            [
                "lbl_available.wav",
                *compose_number_clips(params.get("available_kg", 0)),
                "lbl_kg.wav",
            ]
        )
        committed_kg = float(params.get("committed_kg", 0) or 0)
        if committed_kg > 0:
            seq.extend(["lbl_committed.wav", *compose_number_clips(committed_kg), "lbl_kg.wav"])
        seq.extend(
            [
                "lbl_reserve_price.wav",
                *compose_number_clips(params.get("floor_price_inr", 0)),
                "lbl_rupees_per_kg.wav",
                _auction_status_clip(str(params.get("auction_status") or "ACTIVE")),
                _order_status_clip(params.get("order_status")),
            ]
        )
        order_qty = float(params.get("order_qty_kg", 0) or 0)
        if order_qty > 0:
            seq.extend(["lbl_order_qty.wav", *compose_number_clips(order_qty), "lbl_kg.wav"])
        seq.extend(_deadline_clips(params.get("remaining_minutes")))
        seq.append("lbl_main_menu_1.wav")
        return seq

    if key == "STATUS_SELECT_LISTING":
        items = list(params.get("options_items") or [])
        if not items:
            return []
        seq.append("lbl_select_listing_intro.wav")
        for item in items:
            seq.extend(["lbl_option.wav", *compose_number_clips(int(item["index"]))])
            seq.extend(_crop_clip(item.get("crop_code")))
            seq.extend([*compose_number_clips(item.get("available_kg", 0)), "lbl_kg.wav"])
            seq.append(_auction_status_clip(str(item.get("auction_status") or "ACTIVE")))
        return seq

    if key == "OFFER_SELECT":
        items = list(params.get("options_items") or [])
        if not items:
            return []
        seq.append("lbl_select_offer_intro.wav")
        for item in items:
            seq.extend(["lbl_option.wav", *compose_number_clips(int(item["index"]))])
            seq.extend(_crop_clip(item.get("crop_code")))
            seq.extend([*compose_number_clips(item.get("qty_kg", 0)), "lbl_kg.wav"])
            seq.extend(
                [
                    "lbl_net_income.wav",
                    *compose_number_clips(item.get("net_inr", 0)),
                    "lbl_rupees.wav",
                ]
            )
        return seq

    if key == "OFFER_APPROVAL":
        if not params.get("crop_code") and "net_inr" not in params:
            return []
        seq.extend(["lbl_crop.wav", *_crop_clip(params.get("crop_code"))])
        seq.extend(
            ["lbl_committed.wav", *compose_number_clips(params.get("qty_kg", 0)), "lbl_kg.wav"]
        )
        seq.extend(
            [
                "lbl_total_value.wav",
                *compose_number_clips(params.get("gross_inr", 0)),
                "lbl_rupees.wav",
            ]
        )
        seq.extend(
            [
                "lbl_net_income.wav",
                *compose_number_clips(params.get("net_inr", 0)),
                "lbl_rupees.wav",
            ]
        )
        seq.extend(_deadline_clips(params.get("remaining_minutes")))
        seq.append("lbl_offer_actions.wav")
        return seq

    if key == "PRICE_SELECT_LISTING":
        items = list(params.get("options_items") or [])
        if not items:
            return []
        seq.append("lbl_select_price_intro.wav")
        for item in items:
            seq.extend(["lbl_option.wav", *compose_number_clips(int(item["index"]))])
            seq.extend(_crop_clip(item.get("crop_code")))
            seq.extend([*compose_number_clips(item.get("available_kg", 0)), "lbl_kg.wav"])
            seq.extend(
                [
                    "lbl_existing_price.wav",
                    *compose_number_clips(item.get("floor_price_inr", 0)),
                    "lbl_rupees_per_kg.wav",
                ]
            )
        return seq

    if key == "PRICE_CONFIRM":
        if "price_inr" not in params:
            return []
        if params.get("crop_code"):
            seq.extend(["lbl_crop.wav", *_crop_clip(params.get("crop_code"))])
        if params.get("existing_price_inr") is not None:
            seq.extend(
                [
                    "lbl_existing_price.wav",
                    *compose_number_clips(params["existing_price_inr"]),
                    "lbl_rupees_per_kg.wav",
                ]
            )
        seq.extend(
            [
                "lbl_new_price.wav",
                *compose_number_clips(params["price_inr"]),
                "lbl_rupees_per_kg.wav",
                "lbl_confirm_1_cancel_2.wav",
            ]
        )
        return seq

    if key == "CANCEL_SELECT_LISTING":
        items = list(params.get("options_items") or [])
        if not items:
            return []
        seq.append("lbl_select_cancel_intro.wav")
        for item in items:
            seq.extend(["lbl_option.wav", *compose_number_clips(int(item["index"]))])
            seq.extend(_crop_clip(item.get("crop_code")))
            seq.extend([*compose_number_clips(item.get("available_kg", 0)), "lbl_kg.wav"])
        return seq

    if key == "CANCEL_CONFIRM":
        if "uncommitted_kg" not in params and not params.get("crop_code"):
            return []
        if params.get("crop_code"):
            seq.extend(["lbl_crop.wav", *_crop_clip(params.get("crop_code"))])
        seq.extend(
            [
                "lbl_cancel_uncommitted.wav",
                *compose_number_clips(params.get("uncommitted_kg", 0)),
                "lbl_kg.wav",
                "lbl_confirm_1_cancel_2.wav",
            ]
        )
        return seq

    if key == "SELL_CONFIRM":
        if "quantity_kg" not in params or "price_inr" not in params:
            return []
        seq.extend(["lbl_crop.wav", *_crop_clip(params.get("crop_code"))])
        seq.extend(["lbl_quantity.wav", *compose_number_clips(params["quantity_kg"]), "lbl_kg.wav"])
        seq.extend(
            [
                "lbl_reserve_price.wav",
                *compose_number_clips(params["price_inr"]),
                "lbl_rupees_per_kg.wav",
            ]
        )
        seq.extend(_deadline_clips(params.get("remaining_minutes")))
        seq.append("lbl_sell_confirm_actions.wav")
        return seq

    return []


def concatenate_wav_clips(
    filenames: list[str],
    *,
    audio_dir: pathlib.Path = DEFAULT_TE_AUDIO_DIR,
    out_path: pathlib.Path,
    pause_ms: int = 80,
) -> list[str]:
    """Concatenate valid 8kHz mono 16-bit PCM WAV clips, returning used filenames."""
    silence = b"\x00" * (int(8000 * pause_ms / 1000) * 2)
    frames_parts: list[bytes] = []
    used: list[str] = []

    for name in filenames:
        clip_path = audio_dir / name
        if not clip_path.exists():
            continue
        with wave.open(str(clip_path), "rb") as wf:
            if (wf.getframerate(), wf.getnchannels(), wf.getsampwidth()) != (8000, 1, 2):
                continue
            raw = wf.readframes(wf.getnframes())
        if raw:
            if frames_parts:
                frames_parts.append(silence)
            frames_parts.append(raw)
            used.append(name)

    if not frames_parts:
        return []

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".tmp.wav")
    with wave.open(str(tmp_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"".join(frames_parts))
    tmp_path.replace(out_path)
    return used


def cleanup_expired_dynamic_audio(
    *,
    dynamic_dir: pathlib.Path = DEFAULT_DYNAMIC_AUDIO_DIR,
    ttl_seconds: int = DYNAMIC_AUDIO_TTL_SECONDS,
    now_ts: float | None = None,
) -> int:
    """Delete expired composed dynamic WAV recordings and return removed count."""
    if not dynamic_dir.exists():
        return 0
    cutoff = (now_ts if now_ts is not None else time.time()) - ttl_seconds
    removed = 0
    for path in dynamic_dir.glob("*.wav"):
        try:
            if path.stat().st_mtime <= cutoff:
                path.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed


def _sign_clip(*, clip_id: str, session_id: str, exp: int, secret: str) -> str:
    msg = f"{clip_id}:{session_id}:{exp}".encode()
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_signed_dynamic_audio(
    *,
    clip_id: str,
    session_id: str,
    exp: int,
    sig: str,
    secret: str,
    now_ts: float | None = None,
) -> bool:
    """Verify short-lived HMAC signature and expiration for a dynamic WAV clip."""
    if not secret or not clip_id or not session_id or not sig:
        return False
    current = now_ts if now_ts is not None else time.time()
    if exp < int(current):
        return False
    expected = _sign_clip(clip_id=clip_id, session_id=session_id, exp=exp, secret=secret)
    return hmac.compare_digest(expected, sig)


def compose_signed_dynamic_audio_url(
    prompt_payload: dict[str, Any],
    *,
    session_id: str,
    base_url: str,
    secret: str,
    audio_dir: pathlib.Path = DEFAULT_TE_AUDIO_DIR,
    dynamic_dir: pathlib.Path = DEFAULT_DYNAMIC_AUDIO_DIR,
    ttl_seconds: int = DYNAMIC_AUDIO_TTL_SECONDS,
) -> tuple[str, list[str]] | None:
    """Compose a personalized 8kHz WAV and return (signed_url, used_clips), or None."""
    cleanup_expired_dynamic_audio(dynamic_dir=dynamic_dir, ttl_seconds=ttl_seconds)
    lang = "te" if str(prompt_payload.get("language") or "te").startswith("te") else "en"
    if lang != "te":
        return None
    sequence = compose_prompt_sequence(prompt_payload)
    if not sequence:
        return None

    clip_id = uuid.uuid4().hex
    out_path = dynamic_dir / f"{clip_id}.wav"
    used = concatenate_wav_clips(sequence, audio_dir=audio_dir, out_path=out_path)
    if not used:
        return None

    exp = int(time.time()) + ttl_seconds
    sig = _sign_clip(clip_id=clip_id, session_id=session_id, exp=exp, secret=secret)
    signed_url = (
        f"{base_url.rstrip('/')}/api/v1/ivr/exotel/dynamic-audio/{clip_id}.wav"
        f"?sid={session_id}&exp={exp}&sig={sig}"
    )
    return signed_url, used
