# PolamRaksha — Production Implementation Roadmap & Go-Live Checklist

---

## 1. Recommended Exact Next Task

> **Next Task to Implement:** **Task 1 — Production `orders` Module & Farm-Gate Pricing Alignment**  
> **Why First:** Currently `backend/app/modules/orders/` only has `models.py` (no `service.py` or `router.py`), leaving `/farmer/offers`, `/farmer/orders`, `/buyer/commitments`, `/buyer/orders`, and `/buyer/reliability` as placeholders in the UI and blocking real-world order confirmation, buyer cancellation recovery, collection recording, and cash payment acknowledgement.

---

## 2. Dependency-Aware Implementation Roadmap

| Order | Task | What Must Be Implemented | Affected Modules | External Services | Acceptance Criteria | Est. Effort | Manual Action? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **1** | **Production Orders & Recovery Service/API** | `orders/service.py` + `orders/router.py`: `GET /orders/mine`, `POST /orders/{id}/confirm`, `POST /orders/{id}/cancel` (atomic release + standby recovery), `POST /orders/{id}/collect`, `POST /orders/{id}/payment-ack`, `POST /orders/{id}/dispute`. | `backend/app/modules/orders/`, `main.py`, `tests/` | None | Full production lifecycle & cancellation recovery pass via API tests without `demo/` endpoints. | 2–3 days | No |
| **2** | **Enforce Strict Farm-Gate Pricing** | Remove `FARMER_DELIVERY`/`SHARED` transport deductions from `listings/schemas.py`, `logistics/economics.py`, `allocation/service.py`, `analytics/service.py`, `ProduceRegistrationForm.tsx`. | `listings`, `logistics`, `allocation`, `analytics`, `ProduceRegistrationForm.tsx` | None | Farmer net revenue always equals `unit_price * collected_qty`; buyer transport never deducted. | 0.5 day | No |
| **3** | **Wire Farmer & Buyer Order/Reliability UI** | Replace `BuyerSectionPlaceholder` & `FarmerSectionPlaceholder` with real `OrdersPanel`, confirm/cancel/collect/payment-ack buttons, and real `BuyerProfile.reliability_score` API call. Also add collection ETA & transport quote preview to `BidForm.tsx`. | `FarmerDashboard.tsx`, `BuyerDashboard.tsx`, `LiveAuctionView.tsx`, `BidForm.tsx`, `api.ts`, `queries.ts` | None | Zero hardcoded `"100 / 100"` or placeholder routes; full E2E UI flow works. | 2 days | No |
| **4** | **Complete Worker Lifecycle Jobs** | Implement `APPROVAL_DEADLINE`, `BUYER_CONFIRMATION_TIMEOUT`, `COLLECTION_DEADLINE`, `RECOVERY_PROCESS`, and auto-run allocation on `AUCTION_CLOSE`. | `backend/app/workers/jobs.py`, `tests/` | None | Expired confirmations automatically release inventory & trigger standby recovery. | 1–2 days | No |
| **5** | **Production Security Hardening** | Add HTTP rate limiting (`/auth/*`, `/ivr/*`), enforce `COOKIE_SECURE=true` & non-default `IVR_WEBHOOK_SECRET` in prod, add OTP-based PIN reset & account anonymization endpoint. | `core/config.py`, `core/security.py`, `auth/router.py`, `main.py` | DLT/SMS for prod OTP | Brute-force OTP/PIN requests throttled with `429`; prod startup rejects insecure defaults. | 1.5 days | No (SMS later) |
| **6** | **Cloudflare R2 Photo Uploads** | Add `POST /uploads/presign` + mobile camera upload in `ProduceRegistrationForm.tsx` and `VITE_DEFAULT_LOCALE` enum fix (`hi`, `ta`). | `listings`, `ProduceRegistrationForm.tsx`, `env.ts` | Cloudflare R2 | Uploaded produce photos persist across backend restarts. | 1 day | **Yes** (R2 keys) |
| **7** | **Live Telephony IVR & Telugu Audio** | Record remaining Telugu `.wav` prompts in `public/audio/te/`, wire SMS OTP provider, and test live Exotel webhook against `POST /ivr/webhooks/exotel`. | `ivr/prompts.py`, `public/audio/te/`, `notifications/service.py` | Exotel + DLT | Keypad phone call completes listing creation & offer approval in Telugu. | 2–3 days | **Yes** (KYC + DLT) |
| **8** | **Staging Deploy & Playwright + Device QA** | Deploy to MongoDB Atlas + Fly.io/Railway + Cloudflare Pages; run `playwright test` + Android/iOS physical device PWA checks. | `docs/`, CI/CD | Atlas, Fly/Railway, CF Pages | All Playwright specs pass on staging HTTPS/WSS; Android PWA installs cleanly. | 1–2 days | **Yes** (Accounts) |

---

## 3. Final Go-Live Acceptance Checklist

PolamRaksha may be declared **Production / Pilot Ready** only when **all** items below are verified:

- [ ] **P0 Code Complete:** `orders` module, farm-gate pricing enforcement, worker timeout/recovery jobs, and real Buyer/Farmer order UIs are implemented and tested.
- [ ] **Security Verified:** `APP_ENV=production`, `COOKIE_SECURE=true`, `DEMO_MODE_ENABLED=false`, strong `JWT_SECRET_KEY` & `IVR_WEBHOOK_SECRET`, strict `CORS_ORIGINS`, and HTTP rate limiting active.
- [ ] **Database Ready:** MongoDB Atlas replica set running with `0001_initial_mongodb_collections_and_indexes` applied, automated backups enabled, and `/api/v1/ready` returning `200`.
- [ ] **Always-On Worker Verified:** Dedicated `python -m app.workers.runner` process running continuously (non-sleeping) and closing test auctions on deadline.
- [ ] **End-to-End Lifecycle Tested on Staging:** Complete happy-path and buyer-cancellation recovery path verified via Playwright + real HTTPS/WSS.
- [ ] **Keypad IVR Verified (if cellular IVR enabled in pilot):** Real incoming call on Exotel virtual number completes PIN auth, Telugu prompt playback, DTMF entry, and listing creation.
- [ ] **Device Checks:** Tested on at least one Android Chrome smartphone (PWA install + offline draft) and desktop Chrome/Edge.
- [ ] **Legal & Operational Readiness:** Buyer KYC SOP, village operator consent SOP, DLT templates, and APMC/DPDP legal review completed by owner.

