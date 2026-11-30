# PolamRaksha — Final Hackathon MVP Comprehensive Product Audit

**Audit Date:** 2026-11-29  
**Scope:** Full-stack codebase, database models, routers, allocation engine, orders/recovery, security, UI/UX, and quality checks (IVR frozen per simplified hackathon scope).

---

## 1. Executive Summary

PolamRaksha has a **strong, genuinely implemented backend core** (FastAPI modular monolith, PyMongo Async + MongoDB replica set transactions, Argon2id/JWT auth, OR-Tools CP-SAT solver, strict farm-gate pricing, order lifecycle + cancellation recovery, and simplified Exotel IVR with static ngrok domain).

However, **auditing the actual frontend integration reveals specific gaps between backend capabilities and web UI workflows**:
- **Zero P0 backend engine blockers** in core auction/OR-Tools/order math, **but** several important user-facing workflows are **PARTIAL** or **MISSING** in the React dashboards:
  1. **Farmer Dashboard:** No reserve price edit UI (backend `PATCH /listings/{id}` exists), no allocation proposal **Reject** action (missing in both backend & frontend), no live auction bid visibility for farmers, no profile edit UI, and no `NotificationCenter`.
  2. **Buyer Dashboard:** No price/quantity filter controls (only text search), `/buyer/auctions` and `/buyer/bids` render the exact same view as `/buyer`, no profile edit UI, and no `NotificationCenter`.
  3. **Operator Dashboard:** Only onboarding, listing creation, and audit history are wired in the UI; assisted listing edit/cancel, assisted offer approval, and assisted order/collection tracking are **MISSING** from `OperatorDashboard.tsx`.
  4. **Admin Dashboard:** `/admin/auctions`, `/admin/failed-collections`, and `/admin/recovery` all render the same `<AdminRunsView />` (allocation runs) rather than dedicated auction/failed-collection/recovery tables; `useUpdateAdminUserStatusMutation` exists in `queries.ts` but is unused in UI; Crop Catalogue management UI (`POST/PATCH /crops`) is **MISSING**; `AdminAuditView` displays raw UTC strings instead of IST and `AdminDashboard` / `NotificationCenter` contain hardcoded English strings.
  5. **End-to-End Live Verification:** Playwright browser E2E (`frontend/tests/e2e/polamraksha.spec.ts`) and MongoDB-dependent backend tests could not run in this audit pass because Docker Desktop (`localhost:27018`) was not running on the host.

---

## 2. Feature Status Matrix

| Area / Feature | Classification | Evidence / Code Reference |
| --- | --- | --- |
| **Auth (Phone+OTP+PIN, JWT, Argon2id, Lockout)** | **IMPLEMENTED** | [auth/service.py](file:///w:/Projects/polam-raksha/backend/app/modules/auth/service.py), [LoginPage.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/auth/LoginPage.tsx), [RegisterPage.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/auth/RegisterPage.tsx) |
| **Farmer & Buyer Profile Management (View/Edit)** | **MISSING** | No `/farmer/profile` or `/buyer/profile` routes or self-service profile endpoints |
| **Produce Listing Creation & Photo EXIF Stripping** | **IMPLEMENTED** | [listings/router.py](file:///w:/Projects/polam-raksha/backend/app/modules/listings/router.py), [ProduceRegistrationForm.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/listings/ProduceRegistrationForm.tsx) |
| **Farmer Reserve Price Modification** | **PARTIAL** | Backend `PATCH /listings/{id}` exists; `queries.ts` and [FarmerDashboard.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/farmers/FarmerDashboard.tsx) lack edit UI |
| **Farmer Uncommitted Cancellation & Receipt** | **IMPLEMENTED** | [FarmerDashboard.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/farmers/FarmerDashboard.tsx#L179-L207), `PrintableReceiptCard.tsx` |
| **Farmer Live Bid Visibility** | **MISSING** | `FarmerSellHome` does not embed or link to [LiveAuctionView.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/auctions/LiveAuctionView.tsx) |
| **OR-Tools CP-SAT Allocation (`REVENUE_FIRST` / `RESCUE_FIRST`)** | **FULLY VERIFIED** (Unit) | [solver.py](file:///w:/Projects/polam-raksha/backend/app/modules/allocation/solver.py) (unit tests passed in this pass) |
| **Farmer Allocation Approval** | **IMPLEMENTED** | [FarmerDashboard.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/farmers/FarmerDashboard.tsx#L31-L98), [allocation/router.py](file:///w:/Projects/polam-raksha/backend/app/modules/allocation/router.py) |
| **Farmer Allocation Rejection (Web)** | **MISSING** | No `POST /allocations/{run_id}/reject` endpoint or UI button |
| **Buyer Marketplace Discovery & Map** | **PARTIAL** | Text search + Leaflet map in [BuyerDashboard.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/buyers/BuyerDashboard.tsx); missing price/quantity filters; `/auctions` & `/bids` duplicate index view |
| **Buyer Bidding, Revisions, Transport Ack & ETA** | **IMPLEMENTED** | [LiveAuctionView.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/auctions/LiveAuctionView.tsx), [auctions/router.py](file:///w:/Projects/polam-raksha/backend/app/modules/auctions/router.py) |
| **Orders, Confirmation, Collection, Direct Payment Ack & Disputes** | **IMPLEMENTED** | [OrdersPanel.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/orders/OrdersPanel.tsx), [orders/router.py](file:///w:/Projects/polam-raksha/backend/app/modules/orders/router.py) |
| **Buyer Cancellation & Automatic Recovery** | **IMPLEMENTED** | [recovery.py](file:///w:/Projects/polam-raksha/backend/app/modules/orders/recovery.py), [OrdersPanel.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/orders/OrdersPanel.tsx#L64-L75) |
| **Background Worker (Close, Allocate, Timeouts, Outbox)** | **IMPLEMENTED** | [runner.py](file:///w:/Projects/polam-raksha/backend/app/workers/runner.py) |
| **Operator Onboarding & Assisted Listing** | **IMPLEMENTED** | [OperatorDashboard.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/operators/OperatorDashboard.tsx) |
| **Operator Assisted Offers, Price Edit & Order Tracking** | **MISSING** | Not exposed in `OperatorDashboard.tsx` |
| **Admin Overview, User/Buyer Verify, Operator Revoke, Disputes, Analytics** | **PARTIAL** | [AdminDashboard.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/admin/AdminDashboard.tsx); missing user status toggle button, crop CRUD, and distinct auctions/failed-collections/recovery views |
| **Notifications UI Across Roles** | **PARTIAL** | [NotificationCenter.tsx](file:///w:/Projects/polam-raksha/frontend/src/features/notifications/NotificationCenter.tsx) rendered only in Admin, missing in Farmer/Buyer/Operator; hardcoded English text |
| **Multilingual (`en`/`te`/`hi`/`ta`) & PWA** | **PARTIAL** | 100% locale key parity verified (`0` missing keys) + PWA build verified; some Admin/Notification strings bypass `t()` |
| **Simplified Exotel IVR (Option 1 + Option 2 + Option 0 + Static ngrok)** | **IMPLEMENTED** | Option 1 & PIN auth live-verified previously; Option 2 DB status & ngrok gateway health verified |
| **Advanced Personalized IVR & Carrier SMS OTP** | **DEFERRED** | Preserved behind `IVR_ADVANCED_FEATURES_ENABLED=false`, `IVR_DYNAMIC_AUDIO_ENABLED=false`, `OTP_PROVIDER=local_dev` |

---

## 3. Detailed Role & Subsystem Findings

### Farmer Application
- **Working:** Registration/login, produce listing with urgency/deadline preview, photo upload (EXIF stripped), uncommitted cancellation with confirm dialog, printable receipt, OR-Tools run + approve, `OrdersPanel` (record collection, payment ack, raise dispute), `MarketReferencePricesView`, `FarmerVoiceHelpView`.
- **Gaps:**
  1. Cannot edit reserve price on eligible `ACTIVE` listings from UI (`PATCH /api/v1/listings/{id}` unused).
  2. Cannot reject an allocation proposal from web UI.
  3. Cannot inspect live competing buyer bids or countdown on own auction from `FarmerSellHome`.
  4. No `NotificationCenter` rendered in `FarmerDashboard.tsx`.
  5. No Farmer Profile view/edit page.

### Buyer Application
- **Working:** Registration/login, auction discovery with crop/location search, Leaflet map, live WebSocket auction view with bid submission/revisions, ETA, `BUYER_PICKUP` transport responsibility, standby deadline, `OrdersPanel` (confirm, cancel with recovery feedback, payment ack, dispute), reliability score card.
- **Gaps:**
  1. Missing max-price and min-quantity filters in `BuyerDiscoveryHome`.
  2. `/buyer/auctions` and `/buyer/bids` render `<BuyerDiscoveryHome />` identically without filtering to buyer's active bids.
  3. No `NotificationCenter` rendered in `BuyerDashboard.tsx`.
  4. No Buyer Profile view/edit page.

### Operator Application
- **Working:** Consent-recorded farmer onboarding (`IN_PERSON_VERBAL`, `KEYPAD_PIN`, `SIGNED_FORM`), assisted listing creation for assigned farmers, audit history table.
- **Gaps:**
  1. No UI for assisted offer review/approval, reserve price modification, listing cancellation, or order/collection tracking for assigned farmers.

### Administrator Application
- **Working:** Operational overview (real MongoDB counts + worker queue + integration statuses), buyer verification (`Verify Buyer`), operator permission revocation (`Revoke`), dispute resolution (`Mark Resolved`), `ImpactAnalyticsView`, `DemoControlPanel`, `NotificationCenter`.
- **Gaps:**
  1. `/admin/auctions`, `/admin/failed-collections`, and `/admin/recovery` all mount the exact same `<AdminRunsView />` (allocation runs) rather than dedicated auction/failed-collection/recovery lists.
  2. `useUpdateAdminUserStatusMutation` (`PATCH /admin/users/{id}/status`) is defined in `queries.ts` but has no activate/deactivate button in `AdminDashboard.tsx`.
  3. No Crop Catalogue management endpoints or UI (`POST/PATCH /crops`).
  4. `AdminAuditView` renders raw ISO UTC timestamp instead of `formatIstDateTime`, and `AdminDashboard.tsx` has hardcoded English headings/labels.

### Security & Reliability
- Argon2id hashing, short-lived JWT + HttpOnly refresh/CSRF cookies, PIN lockout, RBAC + ownership checks, EXIF GPS stripping, sanitized Exotel logs, and isolated `app.exotel_gateway` (verified `/docs` and `/openapi.json` return `404`) are all intact.
- **Hackathon caveat:** `OTP_PROVIDER=local_dev` exposes `dev_otp_preview` in non-production for local testing; must be disabled (`exotel_sms` + DLT) before public production.

---

## 4. Actual Test & Quality Check Results (This Audit Pass)

| Check | Command | Observed Result |
| --- | --- | --- |
| **Backend Lint** | `cd backend && .venv\Scripts\ruff.exe check app` | **Passed** (0 errors) |
| **Backend Types** | `cd backend && .venv\Scripts\mypy.exe app` | **Passed** (0 issues across 96 files) |
| **Backend Non-DB Unit Tests** | `pytest` on `test_allocation_engine.py` (`not persistence`), `test_exotel_webhook.py` (non-DB), `test_phase2_hardening.py` (non-DB) | **Passed** (all selected non-DB unit tests) |
| **Backend MongoDB Integration Suite** | Full `pytest -v` | **Not Run in This Pass** — Docker Desktop not running (`localhost:27018` refused connection) |
| **Frontend TypeScript** | `cd frontend && npm run typecheck` | **Passed** (0 errors) |
| **Frontend Unit Tests** | `cd frontend && npm test` | **Passed** (**11/11** across 3 files) |
| **Frontend Production & PWA Build** | `cd frontend && npm run build` | **Passed** (`dist/sw.js` + `manifest.webmanifest`) |
| **Locale Parity Check** | Python check across `en`/`te`/`hi`/`ta` JSONs | **Passed** (`0` missing keys) |
| **Playwright E2E** | `npx playwright test` | **Not Run in This Pass** — requires live backend, worker, MongoDB, and frontend servers |
