# PolamRaksha — Phase 1 Implementation Report

**Scope:** Complete Core Marketplace Workflows (Farmer, Buyer, and Operator-Assisted Marketplace)  
**Preserved Systems:** Simplified Telugu Exotel IVR (`1` Sell, `2` Status, `0` Help), permanent ngrok gateway domain, Google OR-Tools CP-SAT allocation math, and strict farm-gate pricing.

---

## 1. Summary of Implemented Features

### 1.1 Farmer Application
- **Reserve Price Editing (`PATCH /api/v1/listings/{listing_id}`):**
  - Executed inside `run_in_transaction` in `backend/app/modules/listings/service.py`.
  - Rejects edits when `listing.status != ACTIVE`, `auction.status not in {OPEN, SCHEDULED}`, or committed inventory exists (`reserved_quantity_grams > 0` or `collected_quantity_grams > 0`).
  - Atomically updates `ProduceListing.floor_price_paise_per_kg` and `Auction.min_bid_paise_per_kg`, emits an `AUCTION_UPDATED` outbox event, and records `LISTING_UPDATED` audit metadata while leaving historical `BidRevision` records immutable.
  - Frontend wired via `useUpdateListingMutation` and `ReservePriceModal` in `frontend/src/features/farmers/ListingManagementControls.tsx` and `FarmerDashboard.tsx`.
- **Farmer Live Auction Visibility:**
  - Added `readOnly?: boolean` to `LiveAuctionView` (`frontend/src/features/auctions/LiveAuctionView.tsx`), suppressing buyer bid submission and buyer-private revision history while keeping WebSocket countdowns, reserve price, highest eligible bid, and active offers.
  - Accessible via **View Live Bids** (`ReadOnlyAuctionModal`) in `FarmerDashboard.tsx` and `OperatorDashboard.tsx`.
- **Allocation Proposal Rejection (`POST /api/v1/allocations/{run_id}/reject`):**
  - Added `is_rejected`, `rejected_at`, and `rejection_reason` to `AllocationRun` and `AllocationRunResponse` (`backend/app/modules/allocation/models.py`, `schemas.py`).
  - Implemented `reject_allocation_run` (`backend/app/modules/allocation/service.py`) transactionally: idempotent on repeat reject, blocks rejecting approved or stale runs, transitions expired uncommitted listings to `EXPIRED`, preserves inventory and bid history, emits `ALLOCATION_REJECTED` outbox + audit event, and enforces operator `consent_confirmed=True`.
  - Frontend wired via `useRejectAllocationMutation` and **Reject Proposal** confirmation dialog (with optional reason) in `AllocationProposalPanel`.

### 1.2 Buyer Application
- **Marketplace Filters (`GET /api/v1/auctions`):**
  - Added backend query parameters (`crop_code`, `q`, `max_price_paise`, `min_qty_grams`, `status_filter`, `limit`, `offset`) in `backend/app/modules/auctions/router.py` & `service.py`.
  - Wired URL-persisted filter controls (`useSearchParams`), **Reset Filters**, matching count, and consistent `ProduceMap` filtering (`allowedListingIds`) in `BuyerDiscoveryHome` (`frontend/src/features/buyers/BuyerDashboard.tsx`).
- **Dedicated Buyer Bids View (`GET /api/v1/auctions/my-bids` & `/buyer/bids`):**
  - Added `BuyerBidSummaryResponse` and `list_buyer_bids` (`backend/app/modules/auctions/service.py`, mounted before `/{auction_id}` in `router.py`), returning latest bid, full revision history, reserve/deadline eligibility (`is_eligible_for_reserve`), allocation outcome (`PENDING_AUCTION`, `ALLOCATED_PENDING_APPROVAL`, `REJECTED`, `APPROVED`, `NOT_SELECTED`), and linked order status.
  - Replaced the duplicate discovery mount on `/buyer/bids` with a dedicated `BuyerBidsView` including a **Revise Bid** navigation action for open/closing auctions.

### 1.3 Operator-Assisted Marketplace
- **Assigned Farmer Workspace (`OperatorDashboard.tsx`):**
  - Assigned farmer selector (`useAssistedOverviewQuery`), assisted produce creation, uncommitted reserve price editing (`ReservePriceModal`), live auction read-only inspection (`ReadOnlyAuctionModal`), uncommitted cancellation, and allocation approval/rejection (`AllocationProposalPanel` with required explicit farmer consent checkbox).
- **Assisted Orders (`/operator/orders` & `GET /api/v1/orders/mine`):**
  - Scoped `list_my_orders` (`backend/app/modules/orders/service.py`) for `UserRole.OPERATOR` to active `AssistedAccessRelationship` records.
  - Added `/operator/orders` to `frontend/src/lib/navigation.ts` and `OperatorDashboard.tsx`, and extended `OrdersPanel.tsx` (`role="OPERATOR"`) for collection recording and self-reported payment acknowledgement.
- **Operator Audit History:**
  - Enhanced `OperatorHistoryView` to resolve `acting_as_farmer_id` to farmer names alongside IST timestamps (`formatIstDateTime`) and resource metadata.

### 1.4 Internationalization (`en`, `te`, `hi`, `ta`)
- Added all Phase 1 translation keys across `frontend/src/locales/{en,te,hi,ta}/common.json` with **0 missing keys** across all 4 locales.

---

## 2. Verification & Test Results

| Check | Command | Observed Result |
| --- | --- | --- |
| Backend Lint | `.venv\Scripts\ruff.exe check app tests/test_phase1_workflows.py` | Passed (0 issues) |
| Backend Typecheck | `.venv\Scripts\mypy.exe app` | Passed (0 issues across 96 source files) |
| Backend Test Suite | `.venv\Scripts\pytest.exe -v` | **66 passed** (including 3 new tests in `tests/test_phase1_workflows.py`) |
| Frontend Typecheck | `npm run typecheck` (`tsc --noEmit`) | Passed (0 errors) |
| Frontend Unit Tests | `npm test` (`vitest run`) | **11 passed** (3 test files) |
| Frontend Production Build | `npm run build` (`vite build`) | Built cleanly (`dist/` + PWA manifest/SW) |
| Locale Parity Check | Node locale key check (`en`, `te`, `hi`, `ta`) | **0 missing keys** in `te`, `hi`, `ta` |
| Playwright E2E Suite | `npx playwright test --workers=1` (against live `uvicorn` + `vite` + local Docker MongoDB `rs0`) | **3 passed** (landing responsive check, full lifecycle + recovery + IVR, Phase 1 Farmer/Buyer/Operator workflows) |
