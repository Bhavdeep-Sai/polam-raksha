# PolamRaksha (పొలంరక్ష) — Final Acceptance Report & Hackathon Release Sign-Off

**Team:** 404 Creeper (The Apollo University — SolveX 2026)  
**Architecture:** React + TypeScript + Vite PWA · FastAPI + PyMongo Async + MongoDB Replica Set · Google OR-Tools CP-SAT · Restricted Exotel IVR Gateway (`:8001`) + ngrok

---

## 1. Final Feature Status
All Phase 1, Phase 2, and Phase 3 acceptance criteria are implemented and verified against real MongoDB replica set transactions and live FastAPI + Vite services:
- **Farmer Role:** Registration/login, Produce Listing, Reserve Price Edit (`PATCH /listings/{id}`), Live Auction Monitoring (`readOnly` `LiveAuctionView`), Cancel Uncommitted, OR-Tools Allocation Review/Approve/Reject, Collection Recording, Self-Reported UPI/Cash Payment Acknowledgement, Orders, Notifications, Voice Help, and Self-Service Profile (`/farmer/profile`).
- **Buyer Role:** Registration/login, Marketplace Discovery with URL-persisted filters & synchronized `ProduceMap`, Live Bidding & Revisions, Dedicated My Bids (`/buyer/bids`), Order Confirmation/Cancellation, Reliability Score, Notifications, and Self-Service Profile (`/buyer/profile`).
- **Operator Role:** Assisted Farmer Onboarding, `Currently Assisting Farmer` workspace, Assisted Listings & Reserve Edits, Consent-enforced Allocation Approval/Rejection, Assisted Orders (`/operator/orders`), Audit History, and Notifications.
- **Administrator Role:** Real Overview Metrics (`/admin`), User Management with self-lockout & last-admin protection, Buyer Verification, Operator Permission Revocation, Auction Monitoring (`/admin/auctions`), Failed Collections (`/admin/failed-collections`), Recovery Monitoring (`/admin/recovery`), Crop Catalogue (`/admin/crops`), Disputes, Impact Analytics, Audit Logs (`/admin/audit`), and Notifications.

---

## 2. Marketplace Acceptance & Recovery Verification (`tests/test_final_acceptance.py`)
1. **100 kg Tomato ₹2,320 Lifecycle (`test_marketplace_acceptance_100kg_tomato_2320_inr_lifecycle`):**
   - Farmer listed **100 kg** Tomato at reserve **₹20/kg**.
   - Buyer A bid **60 kg @ ₹24/kg** (`₹1,440`); Buyer B bid **40 kg @ ₹22/kg** (`₹880`).
   - OR-Tools CP-SAT (`REVENUE_FIRST`) allocated **100 kg** across **2 distinct buyer orders** totaling **₹2,320** (`232,000 paise`) with **₹0 farmer transportation deduction**.
   - Duplicate approval was blocked (`409`), both buyers confirmed, farmer recorded collection & self-reported UPI payments, and `/admin/overview` reported `completed_collections_count == 2`, `total_collected_grams == 100_000`, and `reported_payments_paise == 232_000`.
2. **Cancellation, Recovery & Revoked Operator Security (`test_cancellation_recovery_and_revoked_operator_security`):**
   - Buyer A cancelled their confirmed **60 kg** order; Buyer B's confirmed **40 kg** order remained `CONFIRMED`.
   - Exactly **60 kg** entered recovery (`recovered_total == 60_000`) and created `PENDING_CONFIRMATION` recovery orders requiring fresh buyer confirmation without extending the original spoilage deadline.
   - After admin revoked the operator's `AssistedAccessRelationship`, subsequent operator reserve edits, cancellations, and collection recordings returned `403 Forbidden`.

---

## 3. Operator Consent & Security Verification
- **Relationship Revocation & Active Check:** `authorize_farmer_access` checks `is_active: True` and `revoked_at: None`.
- **Audit Evidence:** `LISTING_UPDATED`, `LISTING_UNCOMMITTED_CANCELLED`, `ALLOCATION_APPROVED`, and `ALLOCATION_REJECTED` record `acting_as_farmer_id` and `consent_evidence: "OPERATOR_RECORDED_ASSISTED_CONSENT"` (distinct from `"FARMER_SELF_AUTHENTICATED"`).
- **Gateway Isolation (`app.exotel_gateway:8001`):** Verified live HTTP probes: `/health` → `200`, `/docs` → `404`, `/openapi.json` → `404`.
- **Deactivated User Lockout:** `get_current_user` rejects deactivated accounts (`401`) even with an existing unexpired JWT.

---

## 4. Responsive, Localization & PWA Verification
- **Responsive Viewports (Playwright Chromium on `vite preview`):**
  - `360 × 800`: `overflow = false` (`16_farmer_mobile_360.png`, `03_mobile_360_landing.png`)
  - `390 × 844`: `overflow = false`
  - `768 × 1024`: `overflow = false`
  - `1440 × 900`: `overflow = false`
- **Localization:** `en`, `te`, `hi`, and `ta` locale files have **0 missing keys**; Telugu Farmer Dashboard rendered and captured (`17_farmer_telugu.png`). Human linguistic review of Telugu/Hindi/Tamil phrasing is recommended before wider public rollout.
- **PWA Verification (`vite preview` on `dist/`):** `/manifest.webmanifest` returned `HTTP 200`, and `navigator.serviceWorker.getRegistration()` returned `true` (`swRegistered: true`). Verified in desktop Chromium; physical mobile device install remains manual.

---

## 5. Exact Automated & E2E Test Results

| Suite | Command | Observed Result |
| --- | --- | --- |
| Backend Lint | `.venv\Scripts\ruff.exe check app tests/test_phase1_workflows.py tests/test_phase2_workflows.py tests/test_final_acceptance.py` | Passed (0 issues) |
| Backend Typecheck | `.venv\Scripts\mypy.exe app` | Passed (0 issues across 96 source files) |
| Backend Test Suite | `.venv\Scripts\pytest.exe -v` | **71 passed** in 43.65s (0 failed) |
| Frontend Typecheck | `npm run typecheck` (`tsc --noEmit`) | Passed (0 errors) |
| Frontend Unit Tests | `npm test` (`vitest run`) | **11 passed** across 3 test files |
| Frontend Production Build | `npm run build` (`vite build`) | Built cleanly (`dist/sw.js`, 106 precache entries) |
| Playwright E2E Suite | `npx playwright test --workers=1` | **4 passed** in 5.8s (0 failed) |
| Locale Key Parity | Node parity check (`en`, `te`, `hi`, `ta`) | **0 missing keys** |
| Exotel Gateway Probe | HTTP GET `/health`, `/docs`, `/openapi.json` on `:8001` | `/health=200`, `/docs=404`, `/openapi.json=404` |

---

## 6. Captured Screenshot Inventory (`docs/screenshots/`)
1. `01_landing_desktop.png`
2. `02_landing_telugu.png`
3. `03_mobile_360_landing.png`
4. `04_farmer_dashboard.png`
5. `05_farmer_allocation_proposal.png`
6. `06_buyer_marketplace.png`
7. `07_operator_dashboard.png`
8. `08_admin_overview.png`
9. `09_admin_auctions.png`
10. `10_admin_crops.png`
11. `11_ivr_simulator.png`
12. `12_buyer_live_bidding.png`
13. `13_buyer_my_bids.png`
14. `14_farmer_orders_collected.png`
15. `15_farmer_profile.png`
16. `16_farmer_mobile_360.png`
17. `17_farmer_telugu.png`

---

## 7. Remaining Limitations & Manual Telephone Verification Checklist
- **Manual Telephone Verification (Pending Live Call):** Call the configured Exotel virtual number through `https://tablet-sharply-justness.ngrok-free.dev` and verify: (1) valid PIN auth with short success audio, (2) Option `1` Sell produce listing creation & visibility in Farmer/Buyer web dashboards, (3) Option `2` Basic produce status, and (4) Option `0` Help.
- **Deferred for Post-Hackathon Production:** Public cloud hosting, TRAI DLT registration (`OTP_PROVIDER=exotel_sms` replacing `local_dev`), and re-enabling advanced personalized dynamic TTS IVR.

---

## 8. Final Release Recommendation
**APPROVED FOR SOLVEX 2026 HACKATHON DEMONSTRATION** (conditioned on completing the 1-minute live Exotel carrier phone call check via `.\scripts\start-dev.ps1` prior to stage presentation).
