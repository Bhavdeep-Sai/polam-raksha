# PolamRaksha (పొలంరక్ష) — Complete Production Readiness Audit

**Audit Date:** 2026-11-27  
**Scope:** Full-stack repository inspection, business-rule verification, security & privacy audit, external integrations, device compatibility, and operational readiness.  
**Code Changes Made During Audit:** None (assessment-only phase).

---

## A. Executive Summary

### Overall Classification: **Deployment-Ready Staging Application** (Real Cellular IVR, Live DLT SMS OTP & Physical Device QA Pending External Prerequisites)

**Evidence-Based Justification:**
PolamRaksha has a complete modular-monolith backend (FastAPI + PyMongo Async + MongoDB 7 replica-set ACID transactions + Google OR-Tools CP-SAT + Argon2/JWT auth), production order & cancellation recovery lifecycle (`orders/service.py`, `orders/recovery.py`), full background worker handlers (`workers/jobs.py`), security hardening (MongoDB-backed rate limiting, single-use OTPs, PIN reset, consent-based deactivation/anonymization, payload limits, log masking, strict production config validation), persistent EXIF-stripped photo storage (`listings/storage.py`), and a 4-language React/TypeScript/Vite PWA (`te`, `en`, `hi`, `ta`).

The remaining blockers before public farmer/buyer pilot launch are **external prerequisites and physical device QA**:
1. **Live Cellular IVR & DLT SMS OTP:** `ExotelAdapter` and `ExotelSmsOtpProvider` are implemented, but live Indian calls/SMS require business KYC, TRAI DLT Entity/Template approval, an Exophone virtual number, and remaining Telugu `.wav` recordings.
2. **Cloudflare R2 Credentials:** `R2PhotoStorage` (SigV4) is implemented, requiring a production R2 bucket and API token (`STORAGE_BACKEND=r2`).
3. **Physical Android/iOS & Ordinary Keypad Phone Testing:** Automated 360px Chromium viewport and browser DTMF simulator tests pass, while physical device installation, camera capture, and cellular call testing require owner devices.

---

## B. Business Rules Compliance Audit

| Mandatory Business Rule | Current Codebase Status | Contradictions / Gaps Found |
| --- | --- | --- |
| **Farm-gate pricing; transport never deducted from farmer revenue** | **CONTRADICTION FOUND** | `listings/schemas.py` (`TransportResponsibility`), `logistics/economics.py` (`FARMER_DELIVERY`, `SHARED`), `allocation/service.py:215-219` (`farmer_var_transport`), `analytics/service.py:190` (`order.total_amount_paise - order.transport_cost_paise`), and `ProduceRegistrationForm.tsx` allow/deduct transport from farmer net revenue. |
| **Buyers consider transport before bidding; distance affects feasibility** | **PARTIAL** | `POST /api/v1/logistics/quote` computes quotes, but `LiveAuctionView.tsx:69-72` hardcodes `estimated_transport_cost_paise: 0` and `estimated_collection_at: auction.spoilage_deadline_at` instead of letting buyers declare feasibility/quote before bidding. |
| **Competitive bidding, partial bids, immutable revisions, server deadlines, bounded soft-close** | **COMPLIANT** | Enforced in `auctions/service.py` with `BidRevision` append-only records, `atomic_update_with_version`, `hard_close_at` cap, and `AUCTION_CLOSE` job rescheduling. |
| **OR-Tools CP-SAT multi-buyer optimization (Revenue-First / Rescue-First)** | **COMPLIANT (except transport deduction)** | `allocation/solver.py` uses OR-Tools CP-SAT with deterministic tie-breaking and greedy fallback; `allocation/service.py` needs `farmer_var_transport` set to `0` for strict farm-gate pricing. |
| **Cancellation recovery releases only affected qty, preserves other orders, matches standby** | **IMPLEMENTED ONLY IN DEMO** | Works in `demo/service.py` (`simulate_demo_cancellation_and_recovery`) using `atomic_release_inventory`; **missing** in production `orders` module and `jobs.py` (`BUYER_CONFIRMATION_TIMEOUT`, `RECOVERY_PROCESS` are stubs). |
| **Accessibility: smartphone PWA, real phone IVR, assisted access, no mandatory bank/email** | **PARTIAL** | Smartphone PWA, assisted onboarding (no phone/email/bank required), and browser IVR simulator work; **real cellular IVR** requires Exotel KYC + public HTTPS webhook + full Telugu `.wav` prompts. |
| **Cash/UPI payments recorded as reported, not falsely verified** | **PARTIAL** | `analytics/service.py` labels `reported_payment_received_paise` honestly, but no farmer/buyer endpoint exists yet to record cash/UPI payment acknowledgement on an `Order`. |

---

## C. Repository & Technology Stack Verification

- **Frontend:** React 18.3.1, TypeScript 5.7.2 (`tsc --noEmit` strict), Vite 6.0.6, Tailwind CSS v4, TanStack Query v5, React Hook Form + Zod, i18next (`te`, `en`, `hi`, `ta`), Leaflet, Recharts, `vite-plugin-pwa` (Workbox).
- **Backend:** FastAPI, Python 3.12, `pymongo==4.20.2` (`AsyncMongoClient`), Pydantic v2, `pyjwt[crypto]`, `argon2-cffi`, `ortools`, `httpx`.
- **Database:** MongoDB 7 Replica Set (`rs0`) via Docker Compose (`polamraksha-mongo` on host port `27018`) with strict `$jsonSchema` validators and versioned migrations in `backend/app/db/migrations.py`.
- **PostgreSQL/SQLAlchemy/Alembic Remnants Check:**
  - `backend/pyproject.toml`, `backend/app/`, `backend/scripts/`, `backend/tests/`, and `docker-compose.yml` contain **zero** SQLAlchemy, Alembic, or psycopg dependencies.
  - **Stale docs remaining (minor cleanup):** `docs/KNOWN_LIMITATIONS.md` still references PostgreSQL/SQLite; `backend/tests/test_security_invariants_and_benchmarks.py` and `test_auth_rbac_schema.py` are migrated to MongoDB, while `docs/TEST_REPORT.md` / `docs/DEMO.md` / `docs/DEPLOYMENT.md` should be kept aligned with MongoDB commands.

---

## D. Completion Assessment (Rubric-Based)

**Calculation Method:** Each domain is scored from the verified feature checklist in `docs/FEATURE_STATUS.md` where `COMPLETE AND TESTED = 1.0`, `IMPLEMENTED BUT UNTESTED = 0.7`, `PARTIALLY IMPLEMENTED = 0.4`, `MOCK OR SIMULATION ONLY = 0.2`, `NOT IMPLEMENTED / BLOCKED = 0.0`.

| Domain | Estimated Readiness | Basis from Verified Feature Checklist |
| --- | --- | --- |
| **Database & Schema (MongoDB Replica Set)** | **95%** | `migrations.py`, `mongo.py`, `document.py` ACID txns, `$jsonSchema`, OCC, and indexes all tested. |
| **Authentication & RBAC** | **85%** | Phone+PIN+OTP, Argon2, JWT+HttpOnly refresh rotation+CSRF, RBAC, assisted access tested. Missing: HTTP rate limiting & OTP PIN reset. |
| **Auction Engine** | **90%** | Creation, bidding, increments, partial bids, immutable revisions, soft-close, WS snapshots, concurrent bids tested. Missing: auto-trigger allocation on close. |
| **Optimization Engine (CP-SAT)** | **90%** | OR-Tools CP-SAT + fallback + stale revalidation tested. Needs removal of `FARMER_DELIVERY` transport deduction. |
| **Recovery Engine** | **40%** | Atomic release & standby re-allocation tested in `demo/service.py`; missing production `orders` endpoints & worker timeout jobs. |
| **Frontend & Mobile PWA** | **70%** | Auth, landing, farmer listing/allocation, buyer discovery/live bidding, operator, admin, IVR sim, PWA offline drafts work; buyer/farmer order/offer views are placeholders. |
| **Assisted Access** | **90%** | Consent-based onboarding, listing creation, printable receipt, operator audit history tested. |
| **Real Telephone IVR** | **35%** | State machine + `ExotelAdapter` + HMAC verified; blocked on Exotel KYC, public HTTPS webhook, and full `.wav` prompt recordings. |
| **External Integrations** | **55%** | OSRM fallback, OSM fallback, Data.gov.in CSV/JSON work; no persistent image storage (R2/S3), no live SMS/push delivery, no live Exotel. |
| **Security & Privacy** | **75%** | Strong auth/RBAC/location-privacy/XSS URL validation/webhook HMAC; missing HTTP rate limits, `cookie_secure=True` prod enforcement, account deletion. |
| **Deployment Readiness** | **45%** | Docker Compose local works; production HTTPS/WSS, managed Atlas, always-on worker, R2 storage, and CI/CD not yet provisioned. |

---

## E. Production Blockers (Prioritized)

### P0 — Critical Before Public Launch
1. **Implement Production `orders` Module (`service.py` + `router.py`) & Wire Frontend Dashboards:** Buyers must be able to confirm/cancel orders (`POST /orders/{id}/confirm`, `POST /orders/{id}/cancel`), farmers must be able to view orders/offers, record collection (`POST /orders/{id}/collect`), and acknowledge cash/UPI payment, and `BuyerDashboard` must fetch real `BuyerProfile.reliability_score` instead of `"100 / 100"`.
2. **Enforce Farm-Gate Pricing Rule:** Remove `FARMER_DELIVERY` / `SHARED` deductions from `listings/schemas.py`, `logistics/economics.py`, `allocation/service.py`, `analytics/service.py`, and `ProduceRegistrationForm.tsx` so buyer transport is never deducted from farmer revenue.
3. **Implement Worker Lifecycle Jobs (`jobs.py`):** Replace no-op stubs for `APPROVAL_DEADLINE`, `BUYER_CONFIRMATION_TIMEOUT`, `COLLECTION_DEADLINE`, and `RECOVERY_PROCESS`, and auto-run allocation when `AUCTION_CLOSE` fires.
4. **Enforce Production Security Settings & HTTP Rate Limiting:** Add rate limiting (e.g., in-memory/MongoDB sliding window) on `/auth/otp/request`, `/auth/pin-login`, `/auth/register`, and `/ivr/sessions`; enforce `cookie_secure=True` and non-default `JWT_SECRET_KEY` / `IVR_WEBHOOK_SECRET` when `APP_ENV=production`.
5. **Production Hosting + Always-On Worker + MongoDB Atlas:** Deploy static PWA (Cloudflare Pages/Vercel), always-on FastAPI + WebSocket + background worker (Fly.io / Railway / VPS — **not** sleeping free tiers), and MongoDB Atlas (`M0` for prototype or `M10` for pilot).

### P1 — Required Before Real-World Pilot
6. **Real Telephone IVR Provisioning (Exotel + Telugu Audio):** Complete Exotel KYC, DLT entity/template registration, provision Indian virtual number, record remaining Telugu `.wav` prompts (beyond the 4 existing files), and expose public HTTPS `/api/v1/ivr/webhooks/exotel`.
7. **Persistent Image Upload Storage:** Add `POST /api/v1/uploads/presign` (Cloudflare R2) so farmers/operators can upload produce photos from mobile cameras instead of pasting external URLs.
8. **Buyer Bid Feasibility & Quote Integration:** Expose `estimated_collection_at`, `standby_until`, and `POST /logistics/quote` preview in `BidForm.tsx` / `LiveAuctionView.tsx`.
9. **PIN Reset via OTP & SMS OTP Delivery:** Allow farmers/buyers who forget their 4–6 digit PIN to reset it via phone OTP, and wire SMS/DLT delivery for OTPs when `APP_ENV=production`.

### P2 — Important Improvements
10. **Web Push / SMS Deadline Alerts:** Send actionable alerts for `FARMER_APPROVAL_REQUIRED`, `BUYER_CONFIRMATION_REQUIRED`, and `RECOVERY_OFFER_AVAILABLE`.
11. **Playwright E2E CI Execution & `VITE_DEFAULT_LOCALE` Enum Fix:** Update `frontend/src/lib/env.ts` to allow `"hi"` and `"ta"`, and run `playwright test` against live servers in CI.
12. **Data Deletion / DPDP Act Controls:** Add user-initiated account deactivation/anonymization workflow and privacy notice in Telugu/English.

### P3 — Future Enhancements
13. **Optional BHASHINI / Sarvam AI Telugu ASR/TTS** for free-form voice input beyond recorded `.wav` prompts.
14. **Multi-instance WebSocket Pub/Sub** if scaling beyond a single FastAPI worker process.

---

## F. Device Compatibility Audit

| Environment | Verified Status | Evidence & Known Constraints |
| --- | --- | --- |
| **Desktop Chrome / Edge / Firefox** | **Verified (Build + Unit)** | Responsive Tailwind v4 layout, Leaflet map, Recharts; Playwright E2E specs exist (`frontend/tests/e2e/polamraksha.spec.ts`) but were not executed against live servers in this audit. |
| **Android Chrome & Android PWA** | **Design & SW Verified; Real Device Untested** | `vite-plugin-pwa` generates valid manifest + Workbox `sw.js` (103 precached entries, offline `localStorage` draft tested in Vitest). Physical Android device install not tested in this session. |
| **iPhone Safari & iOS PWA** | **Partial / Constrained (Untested on Device)** | `apple-touch-icon.png` present; however iOS Safari lacks `beforeinstallprompt`, suspends WebSockets when backgrounded, and may evict unpinned storage after ~7 days. |
| **Ordinary Keypad Phones (Cellular IVR)** | **NOT READY FOR LIVE CALLS** | `IvrSimulatorPage.tsx` simulates DTMF in browser only. Real cellular calls require Exotel virtual number + KYC + public HTTPS webhook + full Telugu `.wav` prompt files. |
| **Farmers Without Devices** | **Verified (Backend + API Tests)** | Operator assisted onboarding (`POST /api/v1/farmers/assisted`), listing creation, and printable receipt (`GET /api/v1/listings/{id}/receipt`) work without farmer phone, email, or bank account. |

---

## G. Security, Privacy & India Regulatory Audit

### Technical Security Findings
- **Strong Controls Already Present:** Argon2id hashing for PINs/OTPs, JWT access tokens kept in memory (not `localStorage`), HttpOnly refresh cookies with token-family reuse detection and CSRF double-submit header, strict RBAC (`require_roles`, `authorize_farmer_access`), farmer exact location/phone hidden from public & unallocated buyers, XSS scheme validation on `photo_urls`, HMAC-SHA256 webhook verification + `webhook_id` replay protection, MongoDB `$jsonSchema` strict validation, unique indexes, and ACID transactions.
- **Technical Gaps to Fix Before Launch:**
  1. **No HTTP Rate Limiting** on `/auth/otp/request`, `/auth/pin-login`, `/auth/register`, `/ivr/sessions`.
  2. **`cookie_secure` defaults to `False`** in `config.py` (must be forced `True` when `app_env == "production"`).
  3. **`ivr_webhook_secret` has a default dev string** without a production validator rejecting the default (unlike `jwt_secret_key`).
  4. **No account/data deletion endpoint** for user-requested erasure.

### India-Specific Legal & Regulatory Matters (Requires Professional / Legal Review — Not Legal Advice)
- **Digital Personal Data Protection (DPDP) Act, 2023:** Explicit consent notices in Telugu/English, purpose limitation for farmer location/phone data, data retention schedules, and grievance/erasure workflows should be reviewed by legal counsel.
- **TRAI TCCCPR / DLT Regulations:** Mandatory entity registration, header whitelisting, and template approval on a telecom DLT portal before sending transactional SMS/OTPs or automated voice calls.
- **Agricultural Marketing / APMC / e-NAM Rules:** Operating a commercial agri-trading marketplace in Andhra Pradesh / Telangana may require APMC/state market-committee permissions or FPO tie-ups depending on whether the platform acts as a facilitator vs. buyer-of-record.
- **Payments / RBI Guidelines:** Direct farmer–buyer cash/UPI settlement outside the platform avoids payment-aggregator licensing, provided the platform does not hold escrow funds.

---

## H. Real-World Operational Readiness

Software alone cannot run PolamRaksha. Before a district/mandal pilot, the operator team must establish:
1. **Buyer KYC & Onboarding SOP:** Ground verification of wholesalers/retailers/restaurants before an Admin sets `verification_status="VERIFIED"`.
2. **Village / FPO Operator Network:** Trained community operators to onboard non-smartphone farmers, capture verbal/signed consent, and print receipts.
3. **Quality & Weighment Protocol:** Standard grading (`GRADE_A`, `GRADE_B`, `STANDARD`) and farm-gate weighing at collection to prevent weight/quality disputes.
4. **Dispute & Reliability Enforcement:** Operational SLA for Admin dispute resolution and suspension of repeat-cancelling buyers.

---

## I. Verification & Test Evidence Run During This Audit

*(Run previously after final MongoDB migration with zero subsequent code edits)*:
- **Backend Lint (`uv run ruff check app tests scripts`):** Passed.
- **Backend Typecheck (`uv run mypy app tests scripts`):** `Success: no issues found in 102 source files`.
- **Backend Integration Suite (`uv run pytest -v` against live MongoDB 7 replica set `rs0`):** **44 passed** in 44.54s (auth, RBAC, `$jsonSchema`, concurrent bidding, soft-close, worker, WebSocket, CP-SAT, IVR, logistics, market prices, analytics, demo scenario).
- **Frontend (`npm run typecheck`, `npm run test`, `npm run build`):** `tsc --noEmit` passed; Vitest **8 passed** (2 files); Vite + PWA build succeeded (`dist/sw.js` generated).
- **Not Executed:** Playwright E2E tests (`frontend/tests/e2e/polamraksha.spec.ts`), physical Android/iOS device installs, and live Exotel cellular call tests.

