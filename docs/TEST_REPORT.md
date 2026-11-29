# PolamRaksha — Verification & Test Report

**Test Date:** 2026-11-27  
**Environment:** Local MongoDB 7 Replica Set (`rs0`, host port `27018`), Python 3.12, Node.js / Vite 6, Playwright Chromium.

---

## 1. Automated Verification Summary

| Suite | Command | Result | Scope Covered |
| --- | --- | --- | --- |
| **Backend Lint** | `python -m ruff check app` | **PASSED (0 errors)** | All 94 Python backend source files |
| **Backend Type Check** | `python -m mypy app` | **PASSED (0 errors)** | Strict type check across 94 backend files |
| **Backend Integration Suite** | `python -m pytest -v` | **52 passed, 0 failed** | Auth/RBAC, Phone+PIN+OTP, PIN reset, account deactivation/anonymization, EXIF/GPS photo stripping, MongoDB replica-set ACID transactions & concurrent bidding, OR-Tools CP-SAT allocation, strict farm-gate pricing, production order lifecycle, partial collection, consecutive cancellation recovery, standby expiry, background worker confirmation timeout, IVR & voice, logistics/market prices, admin/notifications/analytics |
| **Frontend Type Check** | `npm run typecheck` | **PASSED (0 errors)** | Strict `tsc --noEmit` |
| **Frontend Unit & PWA Tests** | `npm run test -- --run` | **8 passed, 0 failed** (2 files) | 4-language switching (`te`, `en`, `hi`, `ta`), offline listing drafts, PWA reconnection |
| **Frontend Production Build** | `npm run build` | **PASSED** | `vite build` + Workbox `generateSW` (104 precache entries) |
| **Playwright E2E Suite** | `npx playwright test` | **2 passed, 0 failed** | 360px mobile landing page overflow check + full production lifecycle against live FastAPI + worker + MongoDB RS + Vite (`Phone+OTP+PIN`, listing, competing bids, allocation, approval, confirmation, cancellation, automatic recovery, partial collection, UPI payment ack, IVR session) |

---

## 2. Failure Scenarios & Edge Cases Verified

- **Buyer cancellation & consecutive cancellations:** Verified in `test_orders_and_recovery.py` and Playwright E2E; inventory releases atomically, standby buyer is matched into a fresh `PENDING_CONFIRMATION` order, and when all standby buyers cancel/exhaust, `UNMATCHED` is returned honestly.
- **Standby expiry & collection deadline expiry:** Verified in `test_orders_and_recovery.py`; expired standby buyers (`standby_until <= now`) are skipped and expired listing deadlines return `EXPIRED_DEADLINE`.
- **Worker confirmation timeout:** Verified in `test_orders_and_recovery.py`; `BUYER_CONFIRMATION_TIMEOUT` expires unconfirmed orders, releases inventory, records reliability penalty, and triggers recovery.
- **Duplicate requests & double collection:** Verified via idempotency keys (`place_or_revise_bid`, `recovery:{order_id}`) and `409` on double collection.
- **Security & EXIF stripping:** Verified in `test_phase2_hardening.py` (production config validation, log masking of phones/OTPs/PINs/Bearer tokens, single-use OTP enforcement, JPEG APP1/GPS stripping, invalid file rejection, consent-based deactivation/anonymization).
- **External provider unavailability:** Verified that unconfigured SMS/Telephone notification channels record `FAILED` honestly and `LocalDevOtpProvider` / `LocalDiskPhotoStorage` provide safe local development fallbacks.
