# PostgreSQL to MongoDB Migration & Rollback Strategy

## 1. Safety Principle
Existing PostgreSQL containers/volumes (`polamraksha-postgres` / `polamraksha_pgdata`) are **never deleted or modified** automatically during the MongoDB cutover.

## 2. Pre-Migration Checklist
1. Take a full logical backup of PostgreSQL before any cutover:
   ```bash
   pg_dump -U polamraksha -d polamraksha -Fc -f polamraksha_pre_mongo_backup.dump
   ```
2. Start the MongoDB 7 replica set (`rs0`) and run versioned schema/index initialization:
   ```bash
   docker compose up -d mongo
   cd backend
   uv run python -m app.db.migrations
   ```
3. Verify MongoDB replica-set readiness:
   - `GET /api/v1/ready` returns `{"status": "ready", "database": "connected"}`.

## 3. Data Migration Strategy (When Existing PostgreSQL Production Data Exists)
1. **Put the application in maintenance mode** (stop `backend` and `worker` writes briefly).
2. **Export PostgreSQL rows** using deterministic UUID strings (`str(id)`), UTC ISO-8601 timestamps, integer paise, and integer grams, mapping each table 1:1 to its MongoDB collection (`users`, `farmer_profiles`, `buyer_profiles`, `crop_catalog`, `produce_listings`, `auctions`, `bid_revisions`, `allocation_runs`, `allocations`, `orders`, `collection_records`, `dispute_cases`, `buyer_reliability_events`, `notifications`, `scheduled_jobs`, `transactional_outbox_events`, `audit_events`, `idempotency_records`, `road_distance_cache`, `market_reference_prices`, `transport_quotes`, `ivr_sessions`).
3. **Set initial `version: 1`** on all migrated `produce_listings`, `auctions`, `orders`, and `scheduled_jobs` documents so optimistic concurrency control works immediately.
4. **Verify counts & invariants** across PostgreSQL vs MongoDB (`total_quantity_grams == available + reserved + collected`, `orders` totals, `users` counts).
5. **Cut over `.env`** to `MONGODB_URI` / `MONGODB_DB` and start `backend` and `worker`.

## 4. Rollback Strategy
1. Keep the PostgreSQL volume (`polamraksha_pgdata`) and `polamraksha_pre_mongo_backup.dump` intact during the post-cutover verification window.
2. If a rollback is required:
   - Stop MongoDB-backed `backend` and `worker`.
   - Check out the pre-MongoDB release tag / branch and restore `.env` `DATABASE_URL` pointing to PostgreSQL.
   - Start PostgreSQL, `backend`, and `worker`.

