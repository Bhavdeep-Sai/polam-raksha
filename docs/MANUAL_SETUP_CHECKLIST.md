# Owner's Manual Setup Checklist — PolamRaksha

> **Security Rule:** Never commit real API keys, connection strings, JWT secrets, or passwords to Git, screenshots, or chat messages. Set them only in local `.env` (gitignored) or your hosting provider's encrypted secrets manager.

---

## Prioritized Mandatory Actions (Required Before Public Launch / Pilot)

### 1. Domain Name & DNS (Cloudflare)
1. **Why required:** Public HTTPS frontend, `wss://` WebSockets, `Secure` HttpOnly cookies, and Exotel webhooks all require a real HTTPS domain.
2. **Where to register:** Any registrar (e.g. Cloudflare Registrar, Namecheap) + free Cloudflare DNS.
3. **Plan:** Free Cloudflare DNS plan.
4. **Required info:** Domain name (e.g. `polamraksha.in`), payment method for domain (~₹900/yr).
5. **Credentials/Config:** Point `app.<domain>` (CNAME to Cloudflare Pages) and `api.<domain>` (CNAME/A to backend host).
6. **Env vars:** `CORS_ORIGINS=["https://app.<domain>"]`, `VITE_API_BASE_URL=https://api.<domain>`, `VITE_WS_BASE_URL=wss://api.<domain>`.
7. **Verification:** `https://app.<domain>` and `https://api.<domain>/api/v1/health` load with valid TLS certificates.
8. **Cost:** ~₹900/year for domain; Cloudflare DNS is free.

### 2. MongoDB Atlas Database (Production Replica Set)
1. **Why required:** Provides managed 3-node MongoDB replica set for multi-document ACID transactions.
2. **Where to register:** [https://cloud.mongodb.com](https://cloud.mongodb.com)
3. **Plan:** `M0 Free` (512 MB, prototype) or `M10 Dedicated` (pilot with automated backups).
4. **Required info:** Email, project name, region (`ap-south-1` Mumbai recommended for Andhra Pradesh/Telangana latency).
5. **How to obtain credentials:** Create Cluster -> **Database Access** (create user with `readWrite` on `polamraksha`) -> **Network Access** (allow backend host egress IPs) -> **Connect -> Drivers -> Python** -> copy SRV URI.
6. **Env var:** `MONGODB_URI` and `MONGODB_DB=polamraksha`.
7. **Local vs Prod:** Keep `mongodb://localhost:27018/polamraksha?directConnection=true` in local `.env`; set `mongodb+srv://...` in production host secrets.
8. **Verification:** Run `python -m app.db.migrations` and check `GET /api/v1/ready` returns `database: "connected"`.
9. **Cost:** \$0 (M0 Free) or ~\$57/month (M10).

### 3. Production Secrets (`JWT_SECRET_KEY` & `IVR_WEBHOOK_SECRET`)
1. **Why required:** Signs JWT access tokens and verifies Exotel webhook HMAC signatures.
2. **How to generate:** Run `python -c "import secrets; print(secrets.token_hex(32))"` twice locally.
3. **Env vars:** `JWT_SECRET_KEY`, `IVR_WEBHOOK_SECRET`, `COOKIE_SECURE=true`, `APP_ENV=production`, `DEMO_MODE_ENABLED=false`.
4. **Cost:** Free.

### 4. Backend, WebSocket & Worker Hosting (Fly.io or Railway)
1. **Why required:** Must run FastAPI + WebSockets + **always-on** background worker (`python -m app.workers.runner`) without sleeping.
2. **Where to register:** [https://fly.io](https://fly.io) or [https://railway.com](https://railway.com).
3. **Plan:** Fly.io Pay-as-you-go (\$5/mo credit with card) or Railway Hobby (\$5/mo).
4. **Required info:** GitHub account + credit/debit card.
5. **Setup:** Deploy `backend/Dockerfile` as two processes (`web`: `uvicorn app.main:app --host 0.0.0.0 --port 8000`, `worker`: `python -m app.workers.runner`).
6. **Verification:** Confirm worker logs show polling and `GET /api/v1/admin/overview` shows pending/completed jobs.
7. **Cost:** ~\$5–\$20/month.

### 5. Frontend PWA Hosting (Cloudflare Pages)
1. **Why required:** Serves the React/Vite PWA over global HTTPS with Service Worker support.
2. **Where to register:** [https://pages.cloudflare.com](https://pages.cloudflare.com)
3. **Plan:** Free tier.
4. **Build settings:** Root `frontend`, build command `npm ci && npm run build`, output `dist`, env vars `VITE_API_BASE_URL`, `VITE_WS_BASE_URL`, `VITE_DEFAULT_LOCALE=te`.
5. **Verification:** Install PWA on Android Chrome and test offline listing draft.
6. **Cost:** Free.

### 6. Exotel India + TRAI DLT Registration (Required for Real Keypad Phone IVR & Live SMS OTP)
1. **Why required:** Ordinary keypad phones cannot use a browser; they must call an Indian virtual number routed to `/api/v1/ivr/webhooks/exotel`, and Indian transactional SMS OTPs require TRAI DLT registration.
2. **Where to register:**
   - Exotel: [https://exotel.com](https://exotel.com)
   - DLT Portal: Jio TrueConnect ([https://trueconnect.jio.com](https://trueconnect.jio.com)) or Airtel/Vilpower DLT.
3. **Plan:** Exotel entry prepaid tier (~₹9,999/quarter) + 1 virtual Exophone (~₹500–₹1,000/month).
4. **Required documents (Mandatory KYC):** Business incorporation/FPO/Shop & Establishment certificate, Company PAN, GST/MSME certificate, authorized signatory ID & address proof.
5. **Webhook configuration:** In Exotel App Bazaar, create a Passthru/IVR flow pointing to `https://api.<domain>/api/v1/ivr/webhooks/exotel` with `X-Provider-Signature` HMAC using `IVR_WEBHOOK_SECRET`. Map Exotel Telemarketer ID (`1002641844184516305`) on your DLT portal and whitelist OTP/auction SMS templates.
6. **Verification:** Call the Exophone from an ordinary keypad phone, enter PIN + `#`, and verify `ivr_sessions` document creation in MongoDB.
7. **Cost:** Paid (DLT ~₹5,900 one-time + Exotel plan + virtual number + per-minute/SMS credits).

### 7. Cloudflare R2 Object Storage (Required for Mobile Photo Uploads)
1. **Why required:** Persists produce photos across container restarts/redeploys.
2. **Where to register:** [https://dash.cloudflare.com](https://dash.cloudflare.com) -> **R2 Object Storage**.
3. **Plan:** Free tier (10 GB/month, \$0 egress).
4. **Credentials:** Create R2 API Token (Object Read & Write) -> Bucket name, Endpoint URL, Access Key ID, Secret Access Key.
5. **Env vars:** `R2_BUCKET_NAME`, `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` (once upload endpoint is implemented).
6. **Cost:** \$0 within 10 GB/month.

---

## Optional Actions (Enhance Quality, Not Blocking Core Launch)

8. **Data.gov.in API Key (Optional Live Mandi Rates):** Register at [https://data.gov.in](https://data.gov.in) (free account), request AGMARKNET resource key, set `DATA_GOV_IN_API_KEY`. Fallback: CSV/JSON import already works offline.
9. **Self-Hosted OSRM (Optional Road Routing):** Host OSRM with Andhra Pradesh/Telangana OSM extract on a small VPS and set `OSRM_BASE_URL`. Fallback: `road_distance_cache` + Haversine already works offline.
10. **Telugu Voice Studio Recordings / Sarvam AI / BHASHINI:** Record the remaining ~15 Telugu `.wav` prompts in `frontend/public/audio/te/` (free, highest reliability for rural IVR) or register for BHASHINI/Sarvam AI if dynamic free-form TTS/ASR is desired later.

