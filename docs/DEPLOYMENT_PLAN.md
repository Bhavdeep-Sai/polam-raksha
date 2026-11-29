# PolamRaksha — Production Deployment Plan & Architecture Options

---

## 1. Localhost & Development-Only Dependencies Audit

Before public deployment, the following development defaults must be overridden or hardened:

| Item | File | Current Dev Behavior | Required Production Change |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | `frontend/src/lib/env.ts` | Defaults to `http://localhost:8000` | Set to `https://api.<domain>` at Vite build time |
| `VITE_WS_BASE_URL` | `frontend/src/lib/env.ts` | Defaults to `ws://localhost:8000` | Set to `wss://api.<domain>` at Vite build time |
| `VITE_DEFAULT_LOCALE` | `frontend/src/lib/env.ts` | `z.enum(["en", "te"])` | Expand to `z.enum(["en", "te", "hi", "ta"])` |
| `CORS_ORIGINS` | `backend/app/core/config.py` | `["http://localhost:5173", "http://127.0.0.1:5173"]` | Set to `["https://<frontend-domain>"]` |
| `COOKIE_SECURE` | `backend/app/core/config.py` | Defaults to `False` | Must be `true` (enforced over HTTPS) |
| `JWT_SECRET_KEY` | `backend/app/core/config.py` | Placeholder `change-me-...` | Generate 64-char random secret |
| `IVR_WEBHOOK_SECRET` | `backend/app/core/config.py` | Default `dev-ivr-webhook-secret-...` | Override with 32+ char random secret & reject default in prod |
| `MONGODB_URI` | `backend/app/core/config.py` | `mongodb://localhost:27018/polamraksha?directConnection=true` | Set to MongoDB Atlas `mongodb+srv://...` URI |
| `DEMO_MODE_ENABLED` | `.env` | `true` locally | Must be `false` (already rejected in `APP_ENV=production`) |
| `ENABLE_DEMO_SEED` | `.env` | `true` locally | Must be `false` in production |
| Image storage | `listings/schemas.py` | External URL strings only | Add Cloudflare R2 presigned upload endpoint |

---

## 2. Deployment Architecture Options

### Option A: Minimum-Cost Public Prototype (Demo / Judge Testing Only)
- **Stack:** Cloudflare Pages (free) + Fly.io (1× 512MB FastAPI machine + 1× 256MB worker machine within \$5/mo credit) + MongoDB Atlas M0 (free 512 MB 3-node replica set).
- **Limitations:** 512 MB DB storage cap, no Exotel cellular IVR (browser simulator only), no paid SMS OTP, limited RAM for large OR-Tools instances.
- **Cost:** **\$0–\$5/month** (requires credit card on Fly.io; overages billed pay-as-you-go).

### Option B: Reliable Small-Scale Production Pilot (**Recommended for District/Mandal Pilot**)
- **Stack:**
  - **Frontend PWA:** Cloudflare Pages (Free, global HTTPS + HTTP/2 + SPA fallback).
  - **Backend API + WebSockets:** Fly.io or Railway always-on container (2× 512MB–1GB instances or 1× 1GB API + 1× 512MB dedicated worker, **never** scale-to-zero).
  - **Database:** MongoDB Atlas M10 Dedicated (or M0 strictly for <500 users; M10 recommended for continuous backups & SLA).
  - **Object Storage:** Cloudflare R2 (10 GB free/mo, \$0 egress).
  - **Telephony / SMS:** Exotel India (virtual number + Passthru IVR + DLT SMS OTP).
- **Why Recommended:** Always-on background worker guarantees authoritative auction closure and recovery deadlines; native WSS works reliably without sleeping cold-starts; zero ops overhead for MongoDB replica set & TLS.

### Option C: Scalable Production Architecture (Multi-District / State Scale)
- **Stack:** Cloudflare Pages + Containerized FastAPI behind Load Balancer (with sticky sessions or MongoDB Change Streams / lightweight pub-sub for multi-node WebSocket fan-out) + Dedicated Worker Pool + MongoDB Atlas M20/M30 + Cloudflare R2 + Self-hosted OSRM India extract + Exotel multi-channel PRI/SIP + Sentry/Prometheus monitoring.

---

## 3. Secret-Free Production `.env.example` Reference

```env
# Application
APP_NAME=PolamRaksha
APP_ENV=production
LOG_LEVEL=INFO
API_V1_PREFIX=/api/v1

# Security (Generate strong random values; never commit real secrets)
JWT_SECRET_KEY=replace-with-64-char-random-hex-secret
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_REFRESH_token_EXPIRE_DAYS=7
COOKIE_SECURE=true
CORS_ORIGINS=["https://app.polamraksha.in"]
IVR_WEBHOOK_SECRET=replace-with-32-char-random-webhook-secret

# MongoDB (Replica Set or Atlas SRV URI)
MONGODB_DB=polamraksha
MONGODB_URI=mongodb+srv://<db_user>:<db_password>@<cluster>.mongodb.net/polamraksha?retryWrites=true&w=majority

# Worker & Demo Safety (MUST be false in production)
WORKER_POLL_INTERVAL_SECONDS=10
DEMO_MODE_ENABLED=false
DEMO_AUCTION_DURATION_SECONDS=120
ENABLE_DEMO_SEED=false

# Optional External Services
OSRM_BASE_URL=
OSRM_TIMEOUT_SECONDS=2.5
DATA_GOV_IN_API_KEY=

# Frontend Build-Time Variables
VITE_API_BASE_URL=https://api.polamraksha.in
VITE_WS_BASE_URL=wss://api.polamraksha.in
VITE_DEFAULT_LOCALE=te
```
*(Note: `JWT_REFRESH_TOKEN_EXPIRE_DAYS` must be uppercase in `.env`.)*

---

## 4. Step-by-Step Production Deployment Sequence (Option B)

1. **Provision MongoDB Atlas:** Create cluster, create least-privilege DB user, restrict IP access list (or VPC peering), copy `MONGODB_URI`.
2. **Deploy Backend & Worker (Fly.io / Railway):**
   - Set environment secrets (`APP_ENV=production`, `COOKIE_SECURE=true`, `JWT_SECRET_KEY`, `IVR_WEBHOOK_SECRET`, `MONGODB_URI`, `CORS_ORIGINS`, `DEMO_MODE_ENABLED=false`).
   - Run one-off migration: `python -m app.db.migrations`.
   - Start API process: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
   - Start dedicated worker process: `python -m app.workers.runner`.
3. **Verify Backend:**
   - `curl https://api.<domain>/api/v1/health` -> `{"status":"ok",...}`
   - `curl https://api.<domain>/api/v1/ready` -> `{"status":"ready","database":"connected",...}`
4. **Deploy Frontend PWA (Cloudflare Pages):**
   - Build command: `npm ci && npm run build` (with `VITE_API_BASE_URL=https://api.<domain>` and `VITE_WS_BASE_URL=wss://api.<domain>`).
   - Output directory: `dist`.
   - Verify PWA manifest, service worker registration, login, and WSS connection.
5. **Configure Exotel Webhook:** Point Exotel Passthru applet to `https://api.<domain>/api/v1/ivr/webhooks/exotel` with HMAC signature header.
6. **Rollback Plan:** Keep previous container image tag + Atlas point-in-time snapshot; redeploy previous image tag if `/ready` or smoke tests fail.

---

## 5. Cost Estimation (Indicative — Verify Current Rates at Signup)

| Category | Option A (Prototype) | Option B (Small Pilot) | Option C (Multi-District) |
| --- | --- | --- | --- |
| **One-Time Setup** | ₹0 | ~₹5,900 (DLT entity reg) + domain (~₹900/yr) | ~₹5,900 + legal/APMC review |
| **Frontend Hosting (Cloudflare Pages)** | ₹0 | ₹0 | ₹0–\$20/mo |
| **Backend + Worker Hosting** | \$0–\$5/mo (Fly credit) | ~\$10–\$20/mo (2 always-on VMs) | ~\$50–\$150/mo |
| **Database (MongoDB Atlas)** | ₹0 (M0 512MB) | ~\$57/mo (M10) or ₹0 (M0 <512MB) | ~\$140+/mo (M20+) |
| **Telephony & SMS (Exotel)** | ₹0 (browser sim only) | ~₹3,333/mo base (₹9,999/qtr) + ₹500–₹1,000/mo number + usage | Usage-based (₹5,000–₹25,000+/mo) |
| **Object Storage (Cloudflare R2)** | ₹0 (<10 GB) | ₹0 (<10 GB) | ~\$1–\$5/mo |
| **Optional AI/Maps APIs** | ₹0 (fallbacks) | ₹0 (recorded `.wav` + Haversine/OSRM) | ~₹1,000–₹5,000/mo (Sarvam/OSRM VPS) |
| **Estimated Monthly Total** | **~₹0–₹450/mo** | **~₹5,000–₹10,500/mo** (with Exotel + M10) | **~₹20,000–₹45,000+/mo** |

