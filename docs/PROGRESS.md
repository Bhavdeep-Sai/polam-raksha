# Progress Tracker — PolamRaksha (పొలంరక్ష)

## Current Phase
- **Phase 13 — Deployment & Production UI Polish** — **In Progress**
  - Backend live on Render (`polam-raksha.onrender.com`), frontend on Vercel (`polam-raksha-nine.vercel.app`)
  - Admin bootstrapped: `+919000000099` / PIN `9999` via `ensure_default_admin` on startup
  - In-process background worker (`RUN_IN_PROCESS_WORKER=true`) avoids Render paid tier
  - Hamburger mobile nav replacing bottom bar; sidebar hidden for unauthenticated users
  - Location geocoding module with 60+ AP/Telangana locations; map-points API cleaned up
  - **Pending:** Fix `VITE_WS_BASE_URL` on Vercel (`https://` → `wss://`) for real-time WebSocket auctions

---

## Phase Checklist

| Phase | Description | Status |
| --- | --- | --- |
| Phase 0 | Create `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/API.md`, `docs/PROGRESS.md` | **Done** |
| Phase 1 | Architecture Initialization (monorepo, Docker Compose, FastAPI/SQLAlchemy/Alembic, worker skeleton, React/Vite/Tailwind/i18next, OpenAPI TS codegen, health/readiness & test infrastructure) | **Done** |
| Phase 2 | Database Schema (21 tables), Initial Alembic Migration, Argon2/JWT Auth, Refresh-Token Rotation + CSRF, Keypad PIN Lockout, RBAC, Ownership & Operator Assisted-Access, PII Isolation, Demo Seeder & Acceptance Tests | **Done** |
| Phase 3 | Frontend Design System (`#205438`/`#548C55`/`#D9AA44`/`#F7F6EE`, self-hosted Inter & Noto Sans Telugu), Shared Components, Public Landing Page, Auth Flows (Password + Keypad PIN), and Role-Based Dashboards (`FARMER`, `BUYER`, `OPERATOR`, `ADMIN`) | **Done** |
| Phase 4 | Farmer Onboarding, Bilingual Crop Catalog, Produce Registration, Shared Deadline Scheduling Service, Listing Lifecycle & Committed-Inventory Protection, and Operator Assisted Workflows | **Done** |
| Phase 5 | Real-Time Auction Engine (Immutable Bid Revisions, Idempotency, Row-Level Locking, Soft-Close, Transactional Outbox, Persistent Scheduled Jobs, Authenticated WebSockets & Live Auction UI) | **Done** |
| Phase 6 | OR-Tools CP-SAT Allocation Engine (Lexicographic Revenue-First & Rescue-First, Deterministic Greedy Fallback, Exhaustive-Enumeration Verification, Stale-Inventory Revalidation, Farmer Approval & `docs/ALLOCATION.md`) | **Done** |
| Phase 7 | Telugu-First IVR State Machine, Audio Prompt Catalog, Optional Whisper Voice Extractor, Telephony Adapters, Browser DTMF Simulator & Printable Receipts | **Done** |
| Phase 8 | Logistics, Leaflet Map (with Offline List Fallback), OSRM/Cached/Haversine Routing, Transport Economics, Market Reference Prices & `docs/INTEGRATIONS.md` | **Done** |
| Phase 9 | Admin Operations Console, Buyer Verification, Dispute Review, Centralized Outbox Notifications (Deduplicated + WS), IST-Aware Impact Analytics & Recharts Dashboard | **Done** |
| Phase 10 | Progressive Web Application (`vite-plugin-pwa`, Web Manifest, Maskable Icons, Strict NetworkOnly Private API Rules, Offline Farmer Drafts, Online-Only Bid Guards & `docs/PWA.md`) | **Done** |
| Phase 11 | Security & Correctness Review (`errors.py` Validation Fix, `photo_urls` XSS Validation, Failure/Benchmark Suite & `docs/TEST_REPORT.md`) | **Done** |
| Phase 12 | Principal Engineering Code Audit (N+1 Query Elimination, Allocation Hydration Consolidation, `React.lazy()` 58% Initial Bundle Reduction & `docs/CODE_AUDIT.md`) | **Done** |
| Phase 13 | Deployment & Production UI Polish (Render + Vercel, in-process worker, admin seed, hamburger nav, geocoding, map-points, sidebar auth-guard) | **In Progress** |

---

## Notes
- Phase 2 verified with 13 passing Pytest tests (including Alembic `upgrade head` migration, DB inventory constraint checks, RBAC/ownership/assisted-access, and refresh-token rotation/logout), `alembic upgrade head --sql` PostgreSQL DDL compilation, Ruff, Mypy, and frontend OpenAPI TypeScript regeneration + `tsc --noEmit` + Vitest + Vite build.
- Phase 13: `tsc --noEmit` clean, `vite build` succeeds. Backend health check `200 OK`. Admin `+919000000099` / PIN `9999` auto-seeded on startup. **Remaining:** set `VITE_WS_BASE_URL=wss://polam-raksha.onrender.com` in Vercel env vars and redeploy to enable live auction WebSockets.
