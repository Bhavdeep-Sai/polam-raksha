# PolamRaksha — Future Scaling Roadmap

## 1. Enabling Full Dynamic Telugu IVR (Post-Hackathon)

The advanced IVR capabilities are already implemented and tested in the repository behind two feature flags:

```env
IVR_ADVANCED_FEATURES_ENABLED=true
IVR_DYNAMIC_AUDIO_ENABLED=true
```

When enabled:
- **Options 3, 4, 5** become active in the farmer IVR main menu (offer approval, reserve price update, uncommitted inventory cancellation, and multi-listing selection).
- **Dynamic Greeting Audio** (`GET /api/v1/ivr/exotel/audio-prompt`) uses [`audio_composer.py`](file:///w:/Projects/polam-raksha/backend/app/modules/ivr/audio_composer.py) to compose a personalized 8 kHz mono 16-bit PCM WAV from locally cached Telugu clips (`scripts/generate_telugu_audio.py`) and serves it over short-lived HMAC-signed URLs (`/api/v1/ivr/exotel/dynamic-audio/{clip_id}.wav`) with automatic TTL cleanup.

---

## 2. Production Telephony & Messaging

- Complete **TRAI DLT Entity + Sender ID + OTP Template** registration and switch `OTP_PROVIDER=exotel_sms`.
- Upgrade Exotel from trial to a paid virtual number / SIP trunk to remove caller whitelist restrictions.
- Record studio-grade Telugu voice prompts (or curate regional dialects) to replace synthetic `edge-tts` clips.

---

## 3. Institutional & Ecosystem Integrations

- **FPO & Mandi Onboarding / MeeSeva Centers:** Formalize partnerships with Farmer Producer Organizations and village service centers for assisted onboarding and verifiable collection receipts (no official partnership is claimed in the current MVP).
- **Persistent Object Storage:** Switch `STORAGE_BACKEND=r2` (Cloudflare R2 or AWS S3) for durable produce photo storage.
- **Live Road Routing & Mandi Feeds:** Configure self-hosted OSRM (`OSRM_BASE_URL`) and `DATA_GOV_IN_API_KEY` for live Agmarknet reference prices.

---

## 4. Horizontal Infrastructure Scaling

- Move MongoDB to Atlas M10+ dedicated replica set with automated backups.
- Add Redis pub/sub only when scaling beyond a single FastAPI WebSocket instance.
- Separate the background deadline/OR-Tools worker into dedicated autoscaled worker replicas.
