# PolamRaksha — Hackathon MVP Feature Status

**Generated:** 2026-11-28  
**Architecture:** Modular Monolith (FastAPI + PyMongo Async + MongoDB Replica Set + OR-Tools CP-SAT + React/TypeScript/Vite PWA)

---

## 1. Channel Coverage Summary

| Channel | Status | Notes |
| --- | --- | --- |
| **Smartphone & Web (Farmer, Buyer, Operator, Admin)** | Complete | Full RBAC, Phone+OTP+PIN auth, real-time WebSocket auctions, OR-Tools allocation, orders, recovery, direct payment reporting, PWA |
| **Keypad Phone (Telugu IVR via Exotel)** | Complete (Simplified MVP) | PIN auth, Option 1 (Sell Produce), Option 2 (DB-driven 6-state status), Option 0 (Help); 8 kHz mono 16-bit PCM WAV |
| **Assisted Access (Operator / FPO)** | Complete | Consent-recorded farmer onboarding, assisted listing creation, printable receipt, audit trail |

---

## 2. Detailed Feature Audit

### Farmer Dashboard (`/farmer/*`)
- Phone + OTP + PIN registration & login (`+91` normalized, Argon2id hashed PIN, lockout protection) — **Complete**
- Produce listing creation (crop catalog, kg/quintal, strict farm-gate reserve price, urgency/shelf-life deadline, photo upload with EXIF GPS stripping) — **Complete**
- Live auction status & competing buyer bid visibility (WebSocket + TanStack Query fallback) — **Complete**
- Reserve price update & uncommitted inventory cancellation (blocked if committed) — **Complete**
- OR-Tools allocation proposal review, explicit farmer approval / rejection — **Complete**
- Order & collection tracking, recovery/reallocation visibility, direct payment reporting & acknowledgement — **Complete**
- Notifications & Telugu/English/Hindi/Tamil localization — **Complete**

### Buyer Dashboard (`/buyer/*`)
- Registration, login & buyer profile management (admin verification badge) — **Complete**
- Marketplace with crop, location, price, and quantity filtering — **Complete**
- Live auction bidding & immutable bid revision history (requested qty, transport responsibility, collection ETA) — **Complete**
- Fresh buyer confirmation of approved allocations, partial/full collection status updates — **Complete**
- Buyer cancellation triggering automatic standby/re-allocation recovery & reliability score tracking — **Complete**
- Direct payment reporting (cash/UPI reference, never falsely marked independently verified) — **Complete**

### Authorized Operator & Admin Dashboards (`/operator/*`, `/admin/*`)
- Operator consent-recorded farmer registration & assisted produce listing creation — **Complete**
- Admin user management, buyer verification, operator permission revocation, dispute resolution — **Complete**
- System health (`/health`, `/ready`), worker heartbeat & queue visibility, audit logs, impact analytics (`Recharts`, distinguishing demo vs production & cancelled/allocated/collected) — **Complete**

### Advanced IVR (Preserved Behind Feature Flags)
- `IVR_ADVANCED_FEATURES_ENABLED=false` & `IVR_DYNAMIC_AUDIO_ENABLED=false` by default for hackathon stability.
- Preserved in codebase (`audio_composer.py`, `scripts/generate_telugu_audio.py`, `state_machine.py`) for future production rollout: Options 3/4/5, multi-listing selection, automated `edge-tts` Telugu audio generation, and short-lived HMAC-signed dynamic WAV composition.

---

## 3. External Service Limitations & Blockers (Honest Disclosure)

1. **TRAI DLT & SMS Sender ID Pending:** `OTP_PROVIDER=local_dev` is used for isolated/hackathon testing (`dev_otp_preview` shown only in non-production). Real SMS OTP requires `OTP_PROVIDER=exotel_sms` + DLT Entity/Template approval.
2. **Exotel Trial Account Limits:** Trial Exotel numbers only allow outbound/inbound calls with KYC-verified/whitelisted numbers unless upgraded.
3. **No Official MeeSeva / Government Partnership:** Assisted operator onboarding works standalone; MeeSeva/FPO institutional integration is documented only as a future scaling opportunity.
4. **OSRM / data.gov.in:** Both have local fallbacks (`haversine` road-factor estimate and local/seeded reference prices) when external keys/URLs are omitted.
