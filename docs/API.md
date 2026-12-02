# API Specification — PolamRaksha (పొలంరక్ష)

> **Status:** Complete Hackathon MVP (Phases 1–3) implemented on MongoDB replica set + PyMongo Async + FastAPI.

---

## 1. API Conventions

- **Base Prefix:** `/api/v1`
- **OpenAPI Schema:** `GET /api/v1/openapi.json` (`/docs`, `/redoc`)
- **Frontend Type Generation:** Exported via `backend/scripts/export_openapi.py` and compiled into `frontend/src/types/api.ts` with `openapi-typescript`.
- **Error Envelope:**
  ```json
  {
    "error": {
      "code": "string_code",
      "message": "Human-readable safe message",
      "details": {}
    }
  }
  ```
- **Units & Time:** Integer **paise** for currency, integer **grams** for weight, timezone-aware **UTC** ISO-8601 timestamps.

---

## 2. Implemented Endpoints

### System
- `GET /api/v1/health` — Liveness probe.
- `GET /api/v1/ready` — MongoDB readiness probe (`db.command("ping")`; returns `503` with `database_unavailable` if disconnected).

### Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/otp/request` — Request a 6-digit SMS OTP via **Message Central VerifyNow** (Mode A) or isolated **Demo OTP Mode** fallback (Mode B when credits are exhausted for configured synthetic demo identities; Mode C returns `503` for genuine accounts). Enforces 60s resend cooldown, per-phone/IP limits, and daily SMS quota.
- `POST /api/v1/auth/otp/verify` — Verify a 6-digit OTP against Message Central (`VERIFICATION_COMPLETED`) or local Argon2 challenge hash (single-use, max 5 attempts).
- `POST /api/v1/auth/register` — Register a `FARMER` or `BUYER` account (`201 Created`) with verified OTP and Argon2 PIN.
- `POST /api/v1/auth/pin-reset` — Reset login PIN using a single-use `RESET_PIN` OTP challenge.
- `POST /api/v1/auth/login` — Email/phone + password login; returns short-lived Bearer access token and sets HttpOnly `polam_refresh_token` + `polam_csrf_token` cookies.
- `POST /api/v1/auth/pin-login` — Keypad phone + PIN login with failed-attempt lockout (`429 pin_locked`).
- `POST /api/v1/auth/refresh` — Rotates refresh token (enforces `X-CSRF-Token` header for cookie requests; revokes token family on reuse).
- `POST /api/v1/auth/logout` — Revokes refresh token and clears auth cookies.
- `GET /api/v1/auth/me` — Returns authenticated `UserSummary`.

### Farmers & Buyers (`/api/v1/farmers`, `/api/v1/buyers`)
- `POST /api/v1/farmers/assisted` — Assisted farmer registration by `OPERATOR` with recorded consent (no Aadhaar, bank details, or smartphone required).
- `GET /api/v1/farmers/assisted` — List assigned farmers and assisted action audit history for the authenticated `OPERATOR`.
- `GET /api/v1/farmers/me/profile` & `PATCH /api/v1/farmers/me/profile` — Self-service farmer profile read/update (`FARMER` only; phone number read-only; `extra="forbid"`).
- `GET /api/v1/buyers/me/profile` & `PATCH /api/v1/buyers/me/profile` — Self-service buyer profile read/update (`BUYER` only; verification/reliability read-only; resets verified status to `PENDING` on business identity change).
- `GET /api/v1/farmers/{farmer_id}/profile` — Returns farmer PII (`exact_pickup_address`, `phone_number`) only to the farmer themselves or an explicitly assigned active `OPERATOR` (audited).

### Orders & Buyer Reliability (`/api/v1/orders`)
- `GET /api/v1/orders/mine` — List authenticated farmer, buyer, assigned operator (scoped to active `AssistedAccessRelationship` farmers), or admin orders with collected quantities and payment acknowledgement metadata.
- `GET /api/v1/orders/reliability/me` — Buyer reliability summary (`reliability_score`, `completed_orders`, `cancelled_orders`, `has_sufficient_history`, and recent events).
- `GET /api/v1/orders/{order_id}` — Order details with strict ownership/operator authorization.
- `POST /api/v1/orders/{order_id}/confirm` — Buyer pickup confirmation (`PENDING_CONFIRMATION` → `CONFIRMED`).
- `POST /api/v1/orders/{order_id}/cancel` — Buyer/admin order cancellation with transactional inventory release, reliability update, and automatic standby recovery (`orders/recovery.py`).
- `POST /api/v1/orders/{order_id}/collect` — Farmer/operator/admin collection recording (supports full and partial collection; returns uncollected grams to available inventory).
- `POST /api/v1/orders/{order_id}/payment-ack` — Self-reported cash/UPI payment acknowledgement (does not claim independent bank verification).
- `POST /api/v1/orders/{order_id}/dispute` — Raise a dispute case for administrative review.

### Logistics & Market Reference Prices (`/api/v1/logistics`, `/api/v1/market-prices`)
- `POST /api/v1/logistics/quote` — Compute road/cached/approximate distance, travel estimate, and integer-paise transport economics (`BUYER_PICKUP` leaves farmer-paid cost at `0`).
- `GET /api/v1/logistics/map-points` — Approximate produce coordinates publicly; exact pickup coordinates/address only for owner farmer, assigned operator, or buyer with an order.
- `GET /api/v1/market-prices` — Normalized `paise/kg` reference prices with `is_stale`, `is_simulated`, and non-guarantee disclaimer.
- `POST /api/v1/market-prices/import` — Import CSV or JSON market datasets (`ADMIN`/`OPERATOR`).

### IVR & Voice Accessibility (`/api/v1/ivr`) & Printable Receipts
- `GET /api/v1/ivr/prompts` — Centralized Telugu/English audio prompt catalog & transcripts.
- `POST /api/v1/ivr/sessions` — Start or resume an IVR session (with persisted `draft_json`).
- `POST /api/v1/ivr/sessions/{session_id}/dtmf` — Process keypad DTMF input (`*`, `#`, `0-9`) through the provider-independent state machine (rate-limited PIN auth, duplicate webhook protection).
- `POST /api/v1/ivr/webhooks/{provider}` — HMAC-SHA256 authenticated telephony webhook (`asterisk_sip`, `exotel`).
- `POST /api/v1/ivr/voice/extract` — Structured listing field extraction from voice transcript for read-back confirmation.
- `GET /api/v1/listings/{listing_id}/receipt` — Printable listing receipt for no-phone / assisted farmers.

> **Telephony Channel Status:** The Browser DTMF Simulator and Asterisk/Exotel webhook signature & payload contracts are tested locally. Live cellular calls via Exotel/Indian telecom require KYC, TRAI DLT approval, and paid telephony credits.

### Allocations (`/api/v1/allocations`)
- `POST /api/v1/allocations/auctions/{auction_id}/run` — Execute OR-Tools CP-SAT allocation (`REVENUE_FIRST` or `RESCUE_FIRST`) on latest eligible bids (`bid_price_paise_per_kg >= listing.floor_price_paise_per_kg`) and persist `AllocationRun` snapshot + explanations.
- `POST /api/v1/allocations/{run_id}/approve` — Farmer or assigned operator (requires `consent_confirmed: true`) approves allocation; revalidates inventory & deadlines inside a transaction, reserves quantities, and creates `PENDING_CONFIRMATION` orders.
- `POST /api/v1/allocations/{run_id}/reject` — Farmer or assigned operator (requires `consent_confirmed: true`) rejects a pending `SOLVED` proposal with optional `reason`, preserving inventory and bid history (transitions expired uncommitted listings to `EXPIRED`) and emitting `ALLOCATION_REJECTED`.
- `GET /api/v1/allocations/auctions/{auction_id}` — List allocation runs and solver explanations for an auction.
- `GET /api/v1/allocations/runs` — Admin monitoring view of recent allocation runs.

### Auctions & Real-Time Bidding (`/api/v1/auctions`, `/ws/auctions`)
- `GET /api/v1/auctions` — List open and closing auctions (sanitized, no buyer/farmer PII) with optional filters (`crop_code`, `q`, `max_price_paise`, `min_qty_grams`, `status_filter`, `limit`, `offset`).
- `GET /api/v1/auctions/my-bids` — Authenticated buyer's own bid revisions, reserve/deadline eligibility, allocation outcomes, and linked order status.
- `GET /api/v1/auctions/{auction_id}` — Authoritative auction snapshot, server timestamp, eligible active offers, and authenticated buyer's immutable revision history.
- `POST /api/v1/auctions/{auction_id}/bids` — Transactional, idempotent bid placement/revision (`BUYER` only) using MongoDB replica set transactions (`run_in_transaction`) and optimistic version concurrency, competitive increment enforcement, soft-close extension, and outbox event persistence.
- `WS /ws/auctions/{auction_id}?token=<jwt>` — Authenticated WebSocket stream sending an immediate `AUCTION_SNAPSHOT` envelope and polling `transactional_outbox_events` (single-process MVP; horizontal multi-instance WS fan-out is not supported without a shared pub/sub layer).
- `GET /api/v1/crops` — Bilingual/multilingual crop catalog (`include_inactive=true` supported for historical lookup and admin management).
- `POST /api/v1/crops` & `PATCH /api/v1/crops/{crop_id}` — Admin-only crop catalogue creation, multilingual editing, and activation/deactivation (prevents duplicate codes; preserves historical references).
- `GET /api/v1/listings` — Public active/partially-allocated listings exposing only approximate locations (no farmer PII).
- `GET /api/v1/listings/mine` — Owner farmer or assigned operator view including inventory breakdown and auction schedule.
- `POST /api/v1/listings/schedule-preview` — Compute feasible bidding, approval, recovery, and collection deadlines from urgency option (`WITHIN_2H`, `WITHIN_6H`, `WITHIN_12H`, `WITHIN_24H`, `CUSTOM`).
- `POST /api/v1/listings` — Create listing & linked auction (`FARMER` owner or assigned `OPERATOR` only; `BUYER` and `ADMIN` forbidden).
- `PATCH /api/v1/listings/{listing_id}` — Update listing with explicit lifecycle transition & committed-inventory lock enforcement.
- `POST /api/v1/listings/{listing_id}/cancel-uncommitted` — Cancel uncommitted `available_quantity_grams` with audit logging while preserving committed quantities.

### Notifications, Admin & Impact Analytics
- `GET /api/v1/notifications` — List current user's deduplicated notifications (`PENDING`, `DELIVERED`, `FAILED`, `ACKNOWLEDGED`).
- `POST /api/v1/notifications/{notification_id}/acknowledge` — Mark a notification as acknowledged.
- `POST /api/v1/notifications/acknowledge-all` — Mark all unread notifications for the authenticated user as read.
- `WS /ws/notifications?token=<jwt>` — Authenticated WebSocket stream for live notification snapshots.
- `GET /api/v1/admin/overview` — Operational monitoring, farmer/buyer/operator/order/payment counts, worker job/outbox counts, and external integration health (`ADMIN` only).
- `GET /api/v1/admin/auctions` — Admin auction management list with search, crop, and status filters (`ADMIN` only).
- `GET /api/v1/admin/failed-collections` — Admin failed-collections view accurately classifying `CANCELLED_BY_BUYER`, `EXPIRED`, `MISSED_COLLECTION`, and `DISPUTED` (`ADMIN` only).
- `GET /api/v1/admin/recovery` — Admin cancellation recovery tracking view (`ADMIN` only).
- `GET /api/v1/admin/users` & `PATCH /api/v1/admin/users/{user_id}/status` — User management with self-lockout and last-admin protection + audit logging (`ADMIN` only).
- `POST /api/v1/admin/buyers/{buyer_id}/verify` — Buyer verification review with audit logging (`ADMIN` only).
- `GET /api/v1/admin/operator-permissions` & `POST /api/v1/admin/operator-permissions/{relationship_id}/revoke` — Assisted-access governance with audit logging (`ADMIN` only).
- `GET /api/v1/admin/disputes` & `POST /api/v1/admin/disputes/{dispute_id}/resolve` — Dispute review with audit logging (`ADMIN` only).
- `GET /api/v1/admin/audit-events` — Immutable audit event explorer (`ADMIN` only).
- `GET /api/v1/analytics/impact` — IST-aware impact analytics strictly separating production metrics from simulated demo metrics (`ADMIN`/`OPERATOR`).

---

## 3. Telephony Gateway & Architecture Notes

- **Restricted Exotel Gateway (`app.exotel_gateway` on port `8001`):** Exposes only `/health` (`200`), `/api/v1/ivr/exotel/passthru`, `/api/v1/ivr/exotel/switchcase`, `/api/v1/ivr/exotel/audio-prompt`, `/api/v1/ivr/exotel/dynamic-audio/{clip_id}.wav`, and `/api/v1/ivr/audio/{lang}/{filename}` — returning `404` on `/docs`, `/openapi.json`, and all other main application routes.
- **Public Tunnel:** Exposed via permanent ngrok domain (`https://tablet-sharply-justness.ngrok-free.dev`) with `--inspect=false`.
- **OR-Tools CP-SAT Allocation:** Optimizes multi-buyer farm-gate produce allocation (`REVENUE_FIRST` or `RESCUE_FIRST`); buyers arrange and pay transportation separately (`₹0` deducted from farmer proceeds).
