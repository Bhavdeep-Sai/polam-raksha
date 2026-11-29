# Architecture — PolamRaksha (పొలంరక్ష)

> **Status:** MongoDB Replica Set + PyMongo Async Architecture active.

---

## 1. System Overview

PolamRaksha is a **modular monolith** designed for transactional consistency, strict privacy isolation, and multi-channel agricultural surplus recovery.

### Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, TypeScript (strict), Vite 6, Tailwind CSS v4, TanStack Query, i18next (`te`/`en`/`hi`/`ta`) |
| API Contract Sync | `openapi-typescript` generated from FastAPI `openapi.json` |
| Backend | FastAPI (Python 3.12, strict type annotations) |
| Driver, Validation & Migrations | Official PyMongo Async (`pymongo.AsyncMongoClient`), Pydantic v2 document models, versioned `app.db.migrations` |
| Primary Database | MongoDB 7 Replica Set (`rs0` locally via Docker Compose, or MongoDB Atlas via `MONGODB_URI`) |
| Auth & Security | `pyjwt[crypto]` (short-lived access JWT), `argon2-cffi` (keypad PINs & OTPs), HttpOnly refresh cookies + CSRF protection |
| Optimization | Google OR-Tools CP-SAT |
| Testing & Quality | Pytest + Pytest-Asyncio, Ruff, Mypy (backend); Vitest, Testing Library, TypeScript, Playwright (frontend) |

---

## 2. Implemented Backend Modules & Collections

### Core & Database
- `backend/app/core/config.py`: Validated Pydantic `Settings` (`MONGODB_URI`, `MONGODB_DB`, JWT lifetimes, PIN lockout thresholds, cookie security, CORS).
- `backend/app/core/security.py`: Argon2id hashing/verification (`hash_secret`, `verify_secret`), SHA-256 refresh token hashing, opaque token generation, JWT creation/decoding.
- `backend/app/db/mongo.py`: Centralized `AsyncMongoClient` connection manager (UTC `tz_aware=True`), FastAPI `get_db` dependency, `check_db_connection`, and `run_in_transaction` helper.
- `backend/app/db/document.py`: `MongoDocument` Pydantic base class, `atomic_update_with_version` (optimistic concurrency control), `atomic_reserve_inventory`, and `atomic_release_inventory`.
- `backend/app/db/migrations.py`: Versioned MongoDB schema validation (`$jsonSchema`) and unique/compound index initialization tracked in `schema_migrations`.

### MongoDB Collections (`0001_initial_mongodb_collections_and_indexes`)
- **Identity & Access:** `users`, `refresh_tokens`, `farmer_profiles`, `buyer_profiles`, `assisted_access_relationships`, `phone_otp_challenges`.
- **Catalog & Inventory:** `crop_catalog`, `produce_listings` (with strict JSON Schema validation for positive quantities/prices, `version` field, and atomic conditional inventory updates).
- **Auctions & Allocation:** `auctions`, `bid_revisions` (immutable, unique `(auction_id, buyer_id, revision_number)` and `(auction_id, buyer_id, idempotency_key)`), `allocation_runs`, `allocations`.
- **Orders & Logistics:** `orders`, `collection_records`, `dispute_cases`, `transport_quotes`, `road_distance_cache`.
- **Reliability, Channels & System:** `buyer_reliability_events`, `notifications`, `ivr_sessions`, `market_reference_prices`, `scheduled_jobs` (atomic claiming + lease expiry + retries), `transactional_outbox_events`, `audit_events`, `idempotency_records`, `schema_migrations`.

---

## 3. Core Architectural Invariants

- **Single Source of Truth:** All business rules and authorization live in backend application services.
- **Monetary & Quantity Precision:** Integer **paise** for money; integer **grams** for stored quantities.
- **Time Handling:** Timezone-aware **UTC** internally; **IST (`Asia/Kolkata`)** for display.
- **Immutable History:** Bid revisions and audit events are append-only.
- **No Unapproved Infrastructure:** No Redis, Kafka, microservices, Kubernetes, blockchain, or mandatory paid AI services.
