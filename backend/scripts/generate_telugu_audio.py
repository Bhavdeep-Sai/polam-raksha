"""Automated Telugu 8kHz mono 16-bit PCM WAV generator for PolamRaksha IVR.

Uses Microsoft Edge's free neural Telugu voice (``te-IN-ShrutiNeural``) via
``edge-tts`` and PyAV (``av``) to produce 8000 Hz, mono, 16-bit PCM WAV files
in ``frontend/public/audio/te/``. No paid subscription or live-call external
TTS dependency is required: all reusable prompt, crop, label, status, and
number clips are pre-generated and cached locally.

Usage:
    cd backend
    .venv/Scripts/python.exe scripts/generate_telugu_audio.py
    .venv/Scripts/python.exe scripts/generate_telugu_audio.py --check
    .venv/Scripts/python.exe scripts/generate_telugu_audio.py --force
"""

from __future__ import annotations

import argparse
import asyncio
import io
import math
import pathlib
import struct
import sys
import wave
from typing import Any

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
DEFAULT_OUT_DIR = REPO_ROOT / "frontend" / "public" / "audio" / "te"

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Spoken Telugu number words (0..99, hundreds, thousand, lakh, decimal point)
TELUGU_UNITS = [
    "సున్నా",
    "ఒకటి",
    "రెండు",
    "మూడు",
    "నాలుగు",
    "ఐదు",
    "ఆరు",
    "ఏడు",
    "ఎనిమిది",
    "తొమ్మిది",
]
TELUGU_TEENS = [
    "పది",
    "పదకొండు",
    "పన్నెండు",
    "పదమూడు",
    "పద్నాలుగు",
    "పదిహేను",
    "పదహారు",
    "పదిహేడు",
    "పద్దెనిమిది",
    "పంతొమ్మిది",
]
TELUGU_TENS = {
    20: "ఇరవై",
    30: "ముప్పై",
    40: "నలభై",
    50: "యాభై",
    60: "అరవై",
    70: "డెబ్బై",
    80: "ఎనభై",
    90: "తొంభై",
}
TELUGU_HUNDREDS = {
    100: "వంద",
    200: "రెండు వందల",
    300: "మూడు వందల",
    400: "నాలుగు వందల",
    500: "ఐదు వందల",
    600: "ఆరు వందల",
    700: "ఏడు వందల",
    800: "ఎనిమిది వందల",
    900: "తొమ్మిది వందల",
}

CROP_CLIPS: dict[str, str] = {
    "crop_tomato.wav": "టమాటా",
    "crop_onion.wav": "ఉల్లిపాయ",
    "crop_brinjal.wav": "వంకాయ",
}

LABEL_AND_STATUS_CLIPS: dict[str, str] = {
    # Semantic labels & units
    "lbl_crop.wav": "పంట",
    "lbl_quantity.wav": "పరిమాణం",
    "lbl_kg.wav": "కిలోలు",
    "lbl_available.wav": "అందుబాటులో ఉన్న పరిమాణం",
    "lbl_committed.wav": "కేటాయించిన పరిమాణం",
    "lbl_reserve_price.wav": "కనీస ధర కిలోకు",
    "lbl_rupees.wav": "రూపాయలు",
    "lbl_rupees_per_kg.wav": "రూపాయలు కిలోకు",
    "lbl_total_value.wav": "మొత్తం విలువ",
    "lbl_transport.wav": "రవాణా ఖర్చు",
    "lbl_net_income.wav": "నికర ఆదాయం",
    "lbl_deadline.wav": "సేకరణ గడువు",
    "lbl_hours_left.wav": "గంటలు మిగిలి ఉన్నాయి",
    "lbl_minutes_left.wav": "నిమిషాలు మిగిలి ఉన్నాయి",
    "lbl_deadline_expired.wav": "గడువు ముగిసింది",
    "lbl_option.wav": "ఎంపిక",
    "lbl_press.wav": "నొక్కండి",
    "lbl_existing_price.wav": "ప్రస్తుత కనీస ధర కిలోకు",
    "lbl_new_price.wav": "కొత్త కనీస ధర కిలోకు",
    "lbl_cancel_uncommitted.wav": "రద్దు చేయబడే కేటాయించని పరిమాణం",
    "lbl_confirm_1_cancel_2.wav": "నిర్ధారించడానికి 1 నొక్కండి, రద్దు చేయడానికి 2 నొక్కండి.",
    "lbl_main_menu_1.wav": "ప్రధాన మెనూకు 1 నొక్కండి.",
    "lbl_offer_actions.wav": "ఆమోదించడానికి 1 నొక్కండి, తిరస్కరించడానికి 2 నొక్కండి, సహాయానికి 0 నొక్కండి.",
    "lbl_sell_confirm_actions.wav": "నిర్ధారించడానికి 1 నొక్కండి, మార్చడానికి 2 లేదా స్టార్ నొక్కండి.",
    "lbl_select_listing_intro.wav": "మీ పంట జాబితాలలో ఒకదానిని ఎంచుకోండి.",
    "lbl_select_offer_intro.wav": "కొనుగోలు ఆఫర్‌ను ఎంచుకోండి.",
    "lbl_select_price_intro.wav": "ధర మార్చడానికి పంట జాబితాను ఎంచుకోండి.",
    "lbl_select_cancel_intro.wav": "రద్దు చేయడానికి పంట జాబితాను ఎంచుకోండి.",
    "lbl_order_qty.wav": "ఆర్డర్ పరిమాణం",
    # Auction & listing statuses
    "status_auction_open.wav": "వేలం స్థితి: సక్రియంగా ఉంది",
    "status_auction_active.wav": "వేలం స్థితి: సక్రియంగా ఉంది",
    "status_auction_closed.wav": "వేలం స్థితి: ముగిసింది",
    "status_auction_allocated.wav": "వేలం స్థితి: కేటాయించబడింది",
    "status_auction_partially_allocated.wav": "వేలం స్థితి: పాక్షికంగా కేటాయించబడింది",
    "status_auction_completed.wav": "వేలం స్థితి: పూర్తయింది",
    "status_auction_cancelled.wav": "వేలం స్థితి: రద్దు చేయబడింది",
    # Order statuses
    "status_order_pending.wav": "ఆర్డర్ స్థితి: కొనుగోలుదారు నిర్ధారణ కోసం వేచి ఉంది",
    "status_order_confirmed.wav": "ఆర్డర్ స్థితి: నిర్ధారించబడింది",
    "status_order_collected.wav": "ఆర్డర్ స్థితి: సేకరించబడింది",
    "status_order_cancelled.wav": "ఆర్డర్ స్థితి: రద్దు చేయబడింది",
    "status_order_none.wav": "ఆర్డర్ స్థితి: ఇంకా ఆర్డర్ లేదు",
}

# Hackathon MVP static 8kHz mono 16-bit PCM WAV scripts (no dynamic TTS required at call time)
HACKATHON_STATIC_TEXTS: dict[str, str] = {
    "main_menu.wav": (
        "పొలంరక్షకు స్వాగతం. మీ పంటను అమ్మకానికి నమోదు చేయడానికి ఒకటి నొక్కండి. "
        "ఇప్పటికే నమోదు చేసిన పంట స్థితిని తెలుసుకోవడానికి రెండు నొక్కండి. సహాయం కోసం సున్నా నొక్కండి."
    ),
    "produce_active.wav": (
        "మీ పంట అమ్మకానికి నమోదు చేయబడింది. ప్రస్తుతం కొనుగోలుదారుల కోసం వేచి ఉంది. "
        "మరిన్ని వివరాలకు పొలంరక్ష సహాయ కేంద్రాన్ని సంప్రదించండి."
    ),
    "approval_pending.wav": (
        "మీ పంటకు కొనుగోలు ప్రతిపాదన వచ్చింది. ఆఫర్ వివరాలను తెలుసుకొని ఆమోదించడానికి "
        "పొలంరక్ష వెబ్ అప్లికేషన్ లేదా అధీకృత సహాయ కేంద్రాన్ని ఉపయోగించండి."
    ),
    "produce_allocated.wav": (
        "మీ పంటలో కొంత లేదా మొత్తం పరిమాణానికి కొనుగోలు ఆర్డర్ నిర్ధారించబడింది. "
        "పంట సేకరణకు సంబంధించిన వివరాల కోసం కొనుగోలుదారు మిమ్మల్ని సంప్రదిస్తారు. "
        "అవసరమైతే పొలంరక్ష సహాయ కేంద్రాన్ని సంప్రదించండి."
    ),
    "partially_allocated.wav": (
        "మీ పంటలో కొంత భాగానికి కొనుగోలు ఆర్డర్ నిర్ధారించబడింది. "
        "మిగిలిన పంట అమ్మకానికి అందుబాటులో ఉంది. "
        "మరిన్ని వివరాలకు పొలంరక్ష సహాయ కేంద్రాన్ని సంప్రదించండి."
    ),
    "produce_completed.wav": (
        "మీ పంటకు సంబంధించిన సేకరణ పూర్తయింది. పొలంరక్షను ఉపయోగించినందుకు ధన్యవాదాలు."
    ),
    "no_active_listing.wav": (
        "ప్రస్తుతం మీకు సక్రియంగా ఉన్న పంట జాబితాలు లేవు. "
        "కొత్త పంటను అమ్మకానికి నమోదు చేయడానికి మళ్లీ కాల్ చేసి ఒకటి నొక్కండి."
    ),
    "help.wav": (
        "పొలంరక్షలో మీ పంటను నమోదు చేయడానికి ఒకటి నొక్కండి. పంట స్థితిని తెలుసుకోవడానికి రెండు నొక్కండి. "
        "కొనుగోలు ఆఫర్లు, ధర మార్పులు మరియు ఇతర వివరాల కోసం పొలంరక్ష వెబ్ అప్లికేషన్ లేదా అధీకృత సహాయ కేంద్రాన్ని సంప్రదించండి."
    ),
}

# Static prompt text overrides (clean spoken Telugu without {placeholder} braces)
STATIC_PROMPT_TEXTS: dict[str, str] = {
    **HACKATHON_STATIC_TEXTS,
    "offer_approval.wav": "మీ కొనుగోలు ఆఫర్ వివరాలు.",
    "offer_approved.wav": "ఆఫర్ ఆమోదించబడింది. ఆర్డర్లు సృష్టించబడ్డాయి.",
    "offer_rejected.wav": "కొనుగోలు ఆఫర్ తిరస్కరించబడింది. మీ పంట అలాగే ఉంది.",
    "no_pending_offer.wav": "ప్రస్తుతం ఆమోదించాల్సిన కొనుగోలు ఆఫర్లు లేవు. ప్రధాన మెనూకు ఏదైనా కీ నొక్కండి.",
    "offer_select.wav": "కొనుగోలు ఆఫర్‌ను ఎంచుకోండి.",
    "price_select_listing.wav": "ధర మార్చడానికి పంట జాబితాను ఎంచుకోండి.",
    "price_enter_new.wav": "కిలోకు కొత్త కనీస ధర రూపాయలలో నొక్కి హ్యాష్ నొక్కండి.",
    "price_confirm.wav": "కొత్త కనీస ధర నిర్ధారించండి. నిర్ధారించడానికి 1, రద్దుకు 2 నొక్కండి.",
    "price_updated.wav": "మీ కనీస ధర నవీకరించబడింది.",
    "cancel_select_listing.wav": "రద్దు చేయడానికి పంట జాబితాను ఎంచుకోండి.",
    "cancel_confirm.wav": "కేటాయించని పరిమాణాన్ని రద్దు చేయడానికి 1, కొనసాగించడానికి 2 నొక్కండి.",
    "listing_cancelled.wav": "కేటాయించని పంట రద్దు చేయబడింది. నిర్ధారించిన ఆర్డర్లు అలాగే ఉంటాయి.",
    "session_expired.wav": "మీ కాల్ సమయం ముగిసింది. దయచేసి మళ్లీ కాల్ చేయండి.",
}


def build_number_text_map() -> dict[str, str]:
    """Return filename -> spoken Telugu text for reusable number clips."""
    items: dict[str, str] = {}
    for i in range(10):
        items[f"num_{i}.wav"] = TELUGU_UNITS[i]
    for i in range(10, 20):
        items[f"num_{i}.wav"] = TELUGU_TEENS[i - 10]
    for tens_val, tens_word in TELUGU_TENS.items():
        items[f"num_{tens_val}.wav"] = tens_word
        for u in range(1, 10):
            items[f"num_{tens_val + u}.wav"] = f"{tens_word} {TELUGU_UNITS[u]}"
    for h_val, h_word in TELUGU_HUNDREDS.items():
        items[f"num_{h_val}.wav"] = h_word
    items["num_1000.wav"] = "వెయ్యి"
    items["num_100000.wav"] = "లక్ష"
    items["num_point.wav"] = "పాయింట్"
    return items


def build_full_clip_manifest() -> dict[str, str]:
    """Return complete mapping of filename -> Telugu text to synthesize."""
    manifest: dict[str, str] = {}
    manifest.update(STATIC_PROMPT_TEXTS)
    manifest.update(CROP_CLIPS)
    manifest.update(LABEL_AND_STATUS_CLIPS)
    manifest.update(build_number_text_map())
    return manifest


def _trim_pcm_silence(samples: list[int], threshold: int = 350, pad_samples: int = 240) -> list[int]:
    """Trim leading/trailing silence while keeping a short 30ms pad."""
    if not samples:
        return samples
    start = 0
    while start < len(samples) and abs(samples[start]) < threshold:
        start += 1
    end = len(samples) - 1
    while end > start and abs(samples[end]) < threshold:
        end -= 1
    if start >= end:
        return samples[: min(len(samples), 800)]
    s_idx = max(0, start - pad_samples)
    e_idx = min(len(samples), end + pad_samples + 1)
    return samples[s_idx:e_idx]


def _decode_mp3_to_8khz_mono_wav(mp3_bytes: bytes, out_path: pathlib.Path) -> None:
    """Decode MP3 bytes via PyAV and resample to 8000 Hz, mono, 16-bit PCM WAV."""
    import av

    container = av.open(io.BytesIO(mp3_bytes), format="mp3")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=8000)
    pcm_chunks: list[bytes] = []
    for frame in container.decode(audio=0):
        for resampled in resampler.resample(frame):
            pcm_chunks.append(bytes(resampled.planes[0]))
    for resampled in resampler.resample(None):
        pcm_chunks.append(bytes(resampled.planes[0]))

    raw_pcm = b"".join(pcm_chunks)
    n_samples = len(raw_pcm) // 2
    samples = list(struct.unpack(f"<{n_samples}h", raw_pcm[: n_samples * 2]))
    src_rate = getattr(container.streams.audio[0], "sample_rate", 8000) or 8000
    if len(samples) > 0 and src_rate > 8000:
        # Guard against resampler passthrough on certain PyAV builds
        expected_max = int(container.duration / 1_000_000 * 8000 * 1.5) if container.duration else 0
        if expected_max and len(samples) > expected_max * 2:
            ratio = src_rate / 8000.0
            samples = [samples[int(i * ratio)] for i in range(int(len(samples) / ratio))]
    trimmed = _trim_pcm_silence(samples)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(struct.pack(f"<{len(trimmed)}h", *trimmed))


def _synthesize_offline_tone(out_path: pathlib.Path, duration_ms: int = 250) -> None:
    """Offline fallback WAV synthesizer (8kHz mono 16-bit PCM) when no network."""
    n = int(8000 * duration_ms / 1000)
    samples = [int(2000 * math.sin(2 * math.pi * 440 * i / 8000)) for i in range(n)]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))


async def _generate_clip_edge_tts(text: str, voice: str, out_path: pathlib.Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice, rate="+0%")
    buf = io.BytesIO()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio":
            data = chunk.get("data")
            if isinstance(data, (bytes, bytearray)):
                buf.write(data)
    mp3_bytes = buf.getvalue()
    if not mp3_bytes:
        raise RuntimeError(f"Empty audio returned by edge-tts for {out_path.name}")
    _decode_mp3_to_8khz_mono_wav(mp3_bytes, out_path)


def check_inventory(out_dir: pathlib.Path) -> dict[str, Any]:
    """Verify existing WAV files and report format/missing status."""
    manifest = build_full_clip_manifest()
    present: list[str] = []
    invalid_fmt: list[tuple[str, tuple[int, int, int]]] = []
    for p in sorted(out_dir.glob("*.wav")):
        with wave.open(str(p), "rb") as wf:
            fmt = (wf.getframerate(), wf.getnchannels(), wf.getsampwidth() * 8)
        present.append(p.name)
        if fmt != (8000, 1, 16):
            invalid_fmt.append((p.name, fmt))
    missing = sorted(name for name in manifest if name not in set(present))
    return {
        "out_dir": str(out_dir),
        "present_count": len(present),
        "invalid_format": invalid_fmt,
        "missing_count": len(missing),
        "missing_files": missing,
    }


async def generate_all(
    *,
    out_dir: pathlib.Path,
    voice: str,
    force: bool,
    offline_fallback: bool,
    only_hackathon: bool = False,
    concurrency: int = 4,
) -> tuple[int, int, int]:
    manifest = dict(HACKATHON_STATIC_TEXTS) if only_hackathon else build_full_clip_manifest()
    targets = [
        (name, text)
        for name, text in sorted(manifest.items())
        if force or not (out_dir / name).exists()
    ]
    if not targets:
        return 0, 0, len(manifest)

    sem = asyncio.Semaphore(concurrency)
    generated = 0
    failed = 0

    async def _worker(name: str, text: str) -> None:
        nonlocal generated, failed
        out_path = out_dir / name
        async with sem:
            for attempt in range(1, 4):
                try:
                    await _generate_clip_edge_tts(text, voice, out_path)
                    generated += 1
                    return
                except Exception as exc:
                    if attempt == 3:
                        if offline_fallback:
                            _synthesize_offline_tone(out_path)
                            generated += 1
                            return
                        print(f"FAILED {name}: {exc}", file=sys.stderr)
                        failed += 1
                    else:
                        await asyncio.sleep(0.6 * attempt)

    await asyncio.gather(*(_worker(n, t) for n, t in targets))
    return generated, failed, len(manifest)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Telugu 8kHz PCM WAV clips for IVR.")
    parser.add_argument("--out-dir", type=pathlib.Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--voice", default="te-IN-ShrutiNeural")
    parser.add_argument("--force", action="store_true", help="Regenerate existing clips too.")
    parser.add_argument("--check", action="store_true", help="Only verify inventory and WAV format.")
    parser.add_argument(
        "--offline-fallback",
        action="store_true",
        help="Synthesize placeholder 8kHz tone if TTS network is unavailable.",
    )
    parser.add_argument(
        "--only-hackathon",
        action="store_true",
        help="Generate only the 8 static hackathon MVP WAV files.",
    )
    args = parser.parse_args()

    if args.check:
        report = check_inventory(args.out_dir)
        print(report)
        return 0 if not report["invalid_format"] and report["missing_count"] == 0 else 1

    generated, failed, total = asyncio.run(
        generate_all(
            out_dir=args.out_dir,
            voice=args.voice,
            force=args.force,
            offline_fallback=args.offline_fallback,
            only_hackathon=args.only_hackathon,
        )
    )
    report = check_inventory(args.out_dir)
    print(
        f"Generated={generated}, Failed={failed}, ManifestTotal={total}, "
        f"Present={report['present_count']}, InvalidFmt={len(report['invalid_format'])}, "
        f"Missing={report['missing_count']}"
    )
    return 0 if failed == 0 and not report["invalid_format"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
