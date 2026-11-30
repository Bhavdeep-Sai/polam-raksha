# PolamRaksha — Final Release Checklist (SolveX 2026)

| Category | Item | Status | Evidence |
| --- | --- | --- | --- |
| **Roles & Dashboards** | Farmer Dashboard (Sell, Reserve Edit, Live Bids, Approve/Reject, Orders, Profile) | Ready | Verified via `test_phase1_workflows.py`, `test_final_acceptance.py`, Playwright E2E, `04_farmer_dashboard.png` |
| **Roles & Dashboards** | Buyer Dashboard (Filters, Map Sync, Live Bidding, My Bids, Orders, Reliability, Profile) | Ready | Verified via `test_phase1_workflows.py`, `test_final_acceptance.py`, Playwright E2E, `06_buyer_marketplace.png` |
| **Roles & Dashboards** | Operator Dashboard (Onboard, Active Farmer Banner, Assisted Listings/Allocations, Orders, Audit) | Ready | Verified via `test_phase1_workflows.py`, `test_final_acceptance.py`, Playwright E2E, `07_operator_dashboard.png` |
| **Roles & Dashboards** | Admin Dashboard (Overview, Auctions, Failed Collections, Recovery, Users, Crops, Audit, Analytics) | Ready | Verified via `test_phase2_workflows.py`, Playwright E2E, `08_admin_overview.png` |
| **Marketplace Rules** | Integer paise/grams, farm-gate pricing, ₹0 farmer transport deduction | Ready | Verified in `test_final_acceptance.py` (100kg Tomato ₹2,320) & `test_allocation_engine.py` |
| **Security & RBAC** | JWT + Argon2id, deactivated-user lockout, last-admin protection, operator consent & revocation | Ready | Verified in `test_auth_rbac_schema.py`, `test_phase2_workflows.py`, `test_final_acceptance.py` |
| **Exotel IVR & Gateway** | Simplified Telugu IVR (`1` Sell, `2` Status, `0` Help), restricted gateway (`:8001`), ngrok domain | Ready | Automated webhook tests + live `:8001` probe (`/health=200, /docs=404`); **Live call pending manual test** |
| **Localization & UI** | English, Telugu, Hindi, Tamil parity (0 missing keys) + 360/390/768/1440 responsive check | Ready | Locale parity check + Playwright zero-overflow across all 4 viewports + `17_farmer_telugu.png` |
| **PWA** | Manifest, icons, Workbox SW build & registration, honest offline banner | Ready | `vite build` + `PwaOffline.test.tsx` + `vite preview` (`manifestStatus: 200, swRegistered: true`) |
| **Documentation** | `API.md` updated for MongoDB, Demo Guide, Jury Reference, Phase 1–3 & Acceptance Reports | Ready | Updated in `docs/` + 17 screenshots in `docs/screenshots/` |

### Remaining Non-Code Blockers / Manual Steps
1. **Manual Live Exotel Call:** Perform 1 live phone call on the configured Exotel number through `https://tablet-sharply-justness.ngrok-free.dev` before the final jury pitch.
2. **Public Production Deployment:** Deferred until TRAI DLT registration (`OTP_PROVIDER=exotel_sms`) and cloud hosting are provisioned; `OTP_PROVIDER=local_dev` must never be exposed publicly.
