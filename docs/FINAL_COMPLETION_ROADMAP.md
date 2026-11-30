# PolamRaksha — Final Completion Roadmap

**Goal:** Close every P0/P1/P2 gap identified in [`FINAL_PRODUCT_AUDIT.md`](FINAL_PRODUCT_AUDIT.md) without breaking the finalized simplified IVR, OR-Tools allocation, or strict farm-gate pricing.

---

## Phase 1 — P0: Core Role & Marketplace Workflow Completion (Completed)

### 1.1 Farmer Reserve Price Edit & Live Bid Visibility ✅
- **Backend & Frontend:** `PATCH /api/v1/listings/{listing_id}` atomically syncs `Auction.min_bid_paise_per_kg`, rejects edits once inventory is committed, and records `LISTING_UPDATED` + `AUCTION_UPDATED`. Wired via `useUpdateListingMutation` and `ReservePriceModal` in `FarmerDashboard.tsx` & `OperatorDashboard.tsx`.
- **Frontend:** Added **View Live Bids** modal (`ReadOnlyAuctionModal` wrapping `LiveAuctionView readOnly`) so farmers and operators can watch real-time buyer bids and countdowns without buyer bid controls.

### 1.2 Farmer Allocation Proposal Rejection ✅
- **Backend:** Added `POST /api/v1/allocations/{run_id}/reject` in `backend/app/modules/allocation/router.py` & `service.py` (owner farmer or assigned operator with `consent_confirmed=True`; records `ALLOCATION_REJECTED` audit + outbox event, preserves inventory, and marks expired uncommitted listings `EXPIRED`).
- **Frontend:** Added `useRejectAllocationMutation` in `queries.ts` and **Reject Proposal** confirmation dialog (with optional reason) beside **Approve Proposal** in `AllocationProposalPanel`.
- **Regression Test:** Verified in `backend/tests/test_phase1_workflows.py` and `frontend/tests/e2e/polamraksha.spec.ts`.

### 1.3 Buyer Marketplace Filters & "My Bids" View ✅
- **Backend & Frontend:** Added backend filtering (`crop_code`, `q`, `max_price_paise`, `min_qty_grams`, `status_filter`, `limit`, `offset`) to `GET /api/v1/auctions` and wired URL-persisted filter controls, Reset Filters, matching count, and consistent `ProduceMap` filtering in `BuyerDiscoveryHome`.
- **Backend & Frontend:** Added `GET /api/v1/auctions/my-bids` and dedicated `BuyerBidsView` on `/buyer/bids` showing revisions, reserve eligibility, allocation outcome, linked order status, and Revise Bid action.

### 1.4 Operator Assisted Management (Offers, Price/Cancel, Orders) ✅
- **Backend:** Scoped `list_my_orders` in `orders/service.py` to active `AssistedAccessRelationship` farmers for `OPERATOR` and enforced `consent_confirmed=True` on operator allocation approve/reject.
- **Frontend:** Added `/operator/orders` (`OrdersPanel role="OPERATOR"`), assigned farmer listing workspace (create, edit reserve price, view live bids, cancel uncommitted, approve/reject proposals with consent checkbox), and farmer-attributed `OperatorHistoryView`.

---

## Phase 2 — P1: Admin Completeness, Profiles, Notifications & i18n (Completed)

### 2.1 Admin Dashboard Real Views & Controls ✅
- **Backend:** Added `GET /api/v1/admin/auctions`, `GET /api/v1/admin/failed-collections`, `GET /api/v1/admin/recovery`, expanded `/admin/overview` metrics, added last-admin protection on `PATCH /api/v1/admin/users/{id}/status`, and added `POST /api/v1/crops` / `PATCH /api/v1/crops/{id}` (`ADMIN` only).
- **Frontend:** Replaced the duplicate `<AdminRunsView />` mounts on `/admin/auctions`, `/admin/failed-collections`, and `/admin/recovery` with dedicated operational views, wired `useUpdateAdminUserStatusMutation` with search/filters/confirmation dialog, and added `AdminCropsView` at `/admin/crops`.

### 2.2 Notifications Across All Roles & i18n Cleanup ✅
- **Backend & Frontend:** Added `POST /api/v1/notifications/acknowledge-all`, added `HeaderNotificationsButton` drawer in `Header.tsx` across all 4 authenticated roles, and localized `NotificationCenter.tsx` and `AdminDashboard.tsx` across `en`/`te`/`hi`/`ta` with `formatIstDateTime`.

### 2.3 Self-Service Farmer & Buyer Profiles ✅
- **Backend & Frontend:** Added `GET/PATCH /api/v1/farmers/me/profile` and `GET/PATCH /api/v1/buyers/me/profile` (`extra="forbid"`, read-only phone/verification/reliability, re-verification policy on verified business identity changes) and `FarmerProfileView` / `BuyerProfileView` at `/farmer/profile` and `/buyer/profile`.

---

## Phase 3 — P2: Full Integration & E2E Verification

1. Start Docker Desktop (`docker compose up -d mongo`) and run full backend suite:
   ```powershell
   cd backend
   .\.venv\Scripts\ruff.exe check app
   .\.venv\Scripts\mypy.exe app
   .\.venv\Scripts\pytest.exe -v
   ```
2. Start all 5 terminals (`.\scripts\start-dev.ps1`) and execute Playwright E2E:
   ```powershell
   cd frontend
   npm run typecheck
   npm test
   npm run build
   npx playwright test
   ```
3. Run 1 real Exotel phone call test against `https://tablet-sharply-justness.ngrok-free.dev` verifying PIN auth, Option `1` (Sell), Option `2` (Status), and Option `0` (Help).

---

## Phase 4 — P3: Deferred Future Scaling

- Re-enable `IVR_ADVANCED_FEATURES_ENABLED=true` and `IVR_DYNAMIC_AUDIO_ENABLED=true`.
- Complete TRAI DLT registration and switch `OTP_PROVIDER=exotel_sms`.
- Provision always-on cloud backend/worker + Cloudflare R2 (`STORAGE_BACKEND=r2`).

---

## Final Hackathon Readiness Checklist

- [x] P0 items (1.1–1.4) implemented and tested
- [x] P1 items (2.1–2.3) implemented and localized
- [x] Full backend `pytest -v` passes against MongoDB replica set (69 passed)
- [x] Playwright `polamraksha.spec.ts` passes end-to-end (4 passed)
- [ ] Live Exotel call verified on `https://tablet-sharply-justness.ngrok-free.dev` (run manual telephone verification before demo)
