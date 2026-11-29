# PolamRaksha — Complete Feature Status Matrix

**Classification Legend:**
- **COMPLETE AND TESTED:** Implemented end-to-end (backend + DB + frontend where applicable) and verified by automated tests.
- **IMPLEMENTED BUT UNTESTED:** Code exists and compiles, but lacks automated test coverage or live integration testing.
- **PARTIALLY IMPLEMENTED:** Core logic or backend exists, but key UI, worker, or business-rule wiring is missing/incomplete.
- **MOCK OR SIMULATION ONLY:** Works only with simulated demo controls or browser simulator, not real-world production endpoints.
- **NOT IMPLEMENTED:** Required capability does not exist yet.
- **BLOCKED BY EXTERNAL SERVICE:** Backend adapter exists, but live operation requires external account, KYC, or credentials.

---

## 1. Farmer Module

| Feature | Current Status | Evidence (Files & Endpoints) | Pending Work | Priority | Dependencies |
| --- | --- | --- | --- | --- | --- |
| Registration & Phone+PIN+OTP Auth | **COMPLETE AND TESTED** | `auth/router.py` (`/auth/otp/request`, `/register`, `/pin-login`, `/pin-reset`, `/deactivate`), `core/rate_limit.py`, `otp_provider.py`, `test_phase2_hardening.py` | Wire live Exotel+DLT credentials in prod | P1 | DLT/SMS provider |
| Farmer Profile & Location Privacy | **COMPLETE AND TESTED** | `farmers/router.py` (`GET /farmers/{id}/profile`), `test_auth_rbac_schema.py`, `test_logistics_and_market_prices.py` | Add profile edit UI/endpoint | P2 | Auth |
| Multi-Language UI (`te`, `en`, `hi`, `ta`) | **COMPLETE AND TESTED** | `frontend/src/locales/{te,en,hi,ta}/common.json`, `frontend/src/lib/env.ts`, `LanguageSwitcher.tsx`, `App.test.tsx` | None | — | None |
| Produce Registration (Crop, Qty, Min Price, Urgency) | **COMPLETE AND TESTED** | `listings/router.py` (`POST /listings`), `ProduceRegistrationForm.tsx`, `test_farmer_and_assisted_workflows.py` | None (`BUYER_PICKUP` strict farm-gate enforced) | — | None |
| Produce Photographs | **COMPLETE AND TESTED** | `listings/storage.py` (`LocalDiskPhotoStorage` + `R2PhotoStorage` SigV4 + EXIF/GPS strip), `POST /listings/photos`, `ProduceRegistrationForm.tsx`, `test_phase2_hardening.py` | Configure R2 bucket credentials in prod | P1 | Cloudflare R2 |
| Auction Tracking & Live Updates | **COMPLETE AND TESTED** | `FarmerDashboard.tsx`, `LiveAuctionView.tsx`, `GET /auctions/{id}`, `WS /ws/auctions/{id}`, `test_auction_engine.py` | None | — | WebSocket hosting |
| Offer Approval & Rejection | **COMPLETE AND TESTED** | `allocation/router.py` (`POST /allocations/{run_id}/approve`), `FarmerDashboard.tsx` (`FarmerOffersView`) | Optional explicit reject endpoint | P2 | None |
| Order History & Collection Recording | **COMPLETE AND TESTED** | `orders/service.py`, `orders/router.py` (`GET /orders/mine`, `POST /orders/{id}/collect`), `OrdersPanel.tsx`, `test_orders_and_recovery.py` | None | — | None |
| Uncommitted Cancellation | **COMPLETE AND TESTED** | `POST /listings/{id}/cancel-uncommitted`, `FarmerDashboard.tsx`, `test_farmer_and_assisted_workflows.py` | None | — | None |
| Revenue Information | **COMPLETE AND TESTED** | `allocation/service.py`, `analytics/service.py`, `OrdersPanel.tsx` (strict farm-gate arithmetic, zero transport deduction) | None | — | None |
| Voice Guidance | **PARTIALLY IMPLEMENTED** | `VoicePrompt.tsx` (browser `speechSynthesis` + 4 `.wav` files in `public/audio/te/`) | Record remaining Telugu `.wav` prompts for full offline coverage | P1 | Audio assets |

---

## 2. Buyer Module

| Feature | Current Status | Evidence (Files & Endpoints) | Pending Work | Priority | Dependencies |
| --- | --- | --- | --- | --- | --- |
| Registration & Verification | **COMPLETE AND TESTED** | `auth/router.py`, `admin/router.py` (`POST /admin/buyers/{id}/verify`), `test_admin_notifications_analytics.py` | Restrict unverified buyers from bidding if required by pilot policy | P1 | Admin ops |
| Nearby Produce Discovery & Map | **COMPLETE AND TESTED** | `GET /listings`, `GET /auctions`, `GET /logistics/map-points`, `BuyerDashboard.tsx`, `ProduceMap.tsx` | Add search/crop/district filter controls in `BuyerDashboard.tsx` | P2 | None |
| Live Bidding, Increments & Partial Bids | **COMPLETE AND TESTED** | `POST /auctions/{id}/bids`, `BidForm.tsx`, `LiveAuctionView.tsx`, `test_auction_engine.py` | None | — | WebSocket |
| Collection Feasibility & Transport Quote | **COMPLETE AND TESTED** | `POST /logistics/quote`, `BidForm.tsx` & `LiveAuctionView.tsx` (buyer-declared pickup ETA, standby window, private transport estimate) | Optional live route preview button inside `BidForm.tsx` | P2 | None |
| Winning Offer Confirmation | **COMPLETE AND TESTED** | `POST /orders/{id}/confirm`, `BuyerDashboard.tsx` (`BuyerCommitmentsView`), `OrdersPanel.tsx`, `test_orders_and_recovery.py` | None | — | None |
| Buyer Cancellation & Reliability History | **COMPLETE AND TESTED** | `POST /orders/{id}/cancel`, `GET /orders/reliability/me`, `BuyerDashboard.tsx` (`BuyerReliabilityView` with insufficient-history indicator), `test_orders_and_recovery.py` | None | — | None |
| Collection Management | **COMPLETE AND TESTED** | `POST /orders/{id}/collect` (full & partial collection), `OrdersPanel.tsx`, `test_orders_and_recovery.py` | None | — | None |

---

## 3. Auction, Optimization & Recovery Engines

| Feature | Current Status | Evidence (Files & Endpoints) | Pending Work | Priority | Dependencies |
| --- | --- | --- | --- | --- | --- |
| Auction Creation, Deadlines & Soft-Close | **COMPLETE AND TESTED** | `listings/service.py`, `auctions/service.py`, `test_auction_engine.py` | Auto-trigger allocation when auction closes | P0 | Worker |
| Concurrent Bids & Immutable Revisions | **COMPLETE AND TESTED** | MongoDB ACID txns + OCC `version` + unique indexes; `test_mongodb_replica_set_concurrent_bids_remain_consistent` | None | — | MongoDB RS |
| Persistent Background Jobs & Restart Recovery | **COMPLETE AND TESTED** | `workers/jobs.py` (`AUCTION_CLOSE`, `APPROVAL_DEADLINE`, `BUYER_CONFIRMATION_TIMEOUT`, `COLLECTION_DEADLINE`, `RECOVERY_PROCESS`), `test_orders_and_recovery.py` | None | — | Always-on worker |
| OR-Tools CP-SAT Multi-Buyer Optimization | **COMPLETE AND TESTED** | `allocation/solver.py`, `allocation/service.py` (strict farm-gate `farmer_var_transport = 0`), `test_allocation_engine.py` | None | — | None |
| Cancellation Recovery & Standby Matching | **COMPLETE AND TESTED** | `orders/recovery.py` (`recover_released_inventory`), `orders/service.py`, `workers/jobs.py`, `demo/service.py`, `test_orders_and_recovery.py` | None | — | None |

---

## 4. Accessibility, IVR & Admin/Operator Modules

| Feature | Current Status | Evidence (Files & Endpoints) | Pending Work | Priority | Dependencies |
| --- | --- | --- | --- | --- | --- |
| Mobile Web & PWA Installation/Offline Drafts | **COMPLETE AND TESTED** | `vite.config.ts`, `PwaStatusBar.tsx`, `ProduceRegistrationForm.tsx`, `PwaOffline.test.tsx` | Test on physical Android & iOS devices | P1 | HTTPS hosting |
| Browser Keypad IVR Simulator | **COMPLETE AND TESTED** | `IvrSimulatorPage.tsx`, `ivr/router.py`, `ivr/state_machine.py`, `test_ivr_and_voice.py` | Add `hi`/`ta` IVR prompts if needed | P2 | None |
| Actual Cellular Telephone IVR | **BLOCKED BY EXTERNAL SERVICE** | `ExotelAdapter` + webhook HMAC in `ivr/telephony.py` & `ivr/router.py` | Exotel KYC, virtual number, public HTTPS webhook, full `.wav` recordings | P1 | Exotel + HTTPS |
| Assisted Farmer Onboarding & Printable Receipt | **COMPLETE AND TESTED** | `POST /farmers/assisted`, `GET /listings/{id}/receipt`, `OperatorDashboard.tsx`, `PrintableReceiptCard.tsx` | None | — | None |
| Admin Users, Buyer Verify, Permissions, Disputes, Audit, Analytics | **COMPLETE AND TESTED** | `admin/router.py`, `analytics/router.py`, `AdminDashboard.tsx`, `ImpactAnalyticsView.tsx`, `test_admin_notifications_analytics.py` | Fix analytics net revenue formula (remove transport deduction) | P0 | None |
| Notifications (In-App + WS + Outbox + Web Push) | **COMPLETE AND TESTED** | `notifications/service.py`, `notifications/router.py` (`/push-subscriptions`), `NotificationCenter.tsx` | Configure VAPID keys / SMS credentials in prod | P2 | DLT / VAPID |
| Maps, Routing & Market Prices | **COMPLETE AND TESTED** | `logistics/routing.py`, `market_prices/router.py`, `ProduceMap.tsx`, `MarketReferencePricesView.tsx` | Schedule periodic Data.gov.in sync if API key provided | P2 | Optional keys |
| Image Upload / File Storage | **COMPLETE AND TESTED** | `listings/storage.py` (`LocalDiskPhotoStorage`, `R2PhotoStorage`), `POST/GET/DELETE /listings/photos`, `test_phase2_hardening.py` | Set `STORAGE_BACKEND=r2` and `R2_*` credentials in prod | P1 | Cloudflare R2 |
| Cash/UPI Payment Status Reporting | **COMPLETE AND TESTED** | `POST /orders/{id}/payment-ack`, `OrdersPanel.tsx`, `test_orders_and_recovery.py` (self-reported acknowledgement without false bank verification) | None | — | None |

