# PolamRaksha — Free-Tier Deployment & Local Run Guide

## 1. Recommended Free-Tier Stack (Zero Paid Subscriptions)

| Component | Free-Tier / Local Option | Limitations |
| --- | --- | --- |
| **Database** | MongoDB Atlas `M0` (512 MB, replica set built-in) OR local Docker MongoDB replica set (`docker-compose.yml`) | Atlas M0 has 512 MB storage & shared RAM; free-tier clusters pause after extended inactivity |
| **Frontend & PWA** | Cloudflare Pages / Vercel / Netlify static hosting (`frontend/dist`) | Static CDN only; requires `VITE_API_BASE_URL` & `VITE_WS_BASE_URL` pointing to backend |
| **Backend API + Worker + Exotel Gateway** | Local host + permanent ngrok dev domain (`https://tablet-sharply-justness.ngrok-free.dev` with `--inspect=false`, or optional `cloudflared`) for hackathon demo; or Render/Fly.io/Railway | Free-tier web services sleep after idle timeout; ngrok Free requires the local machine and services to stay running during live calls and does not guarantee production SLA |
| **Produce Photos** | Local `uploads/` (dev) or Cloudflare R2 free tier (10 GB/month) | Local `uploads/` is ephemeral on container-based free PaaS; use R2 for persistent PaaS hosting |
| **Telephony (IVR)** | Exotel Trial Account + `OTP_PROVIDER=local_dev` | Trial Exotel restricts calls to verified numbers; SMS OTP requires approved TRAI DLT Entity + Template IDs |

---

## 2. Environment Configuration (`.env`)

Copy `.env.example` to `.env` and set:

```env
APP_ENV=development
MONGODB_URI=mongodb://localhost:27018/polamraksha?directConnection=true
MONGODB_DB=polamraksha
JWT_SECRET_KEY=<32+ char random secret>
IVR_WEBHOOK_SECRET=<24+ char random secret>

# Simplified Hackathon IVR & Permanent ngrok Tunnel
OTP_PROVIDER=local_dev
IVR_ADVANCED_FEATURES_ENABLED=false
IVR_DYNAMIC_AUDIO_ENABLED=false
IVR_TUNNEL_PROVIDER=ngrok
IVR_PUBLIC_BASE_URL=https://tablet-sharply-justness.ngrok-free.dev

# Exotel Credentials (keep private in .env)
EXOTEL_ACCOUNT_SID=polamraksha1
EXOTEL_APP_ID=1410291
EXOTEL_EXOPHONE=04045900062
VITE_IVR_PHONE_NUMBER=04045900062
EXOTEL_REGION=singapore
EXOTEL_SUBDOMAIN=api.exotel.com
```

---

## 3. Five-Terminal Startup (or `.\scripts\start-dev.ps1`)

Run `.\scripts\start-dev.ps1` from `W:\Projects\polam-raksha` (and `.\scripts\stop-dev.ps1` to stop), or start these 5 terminals manually:

1. **MongoDB + FastAPI Backend (port `8000`):**
   ```powershell
   cd W:\Projects\polam-raksha
   docker compose up -d mongo
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Background Worker:**
   ```powershell
   cd W:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m app.workers.runner
   ```
3. **Restricted Exotel Gateway (port `8001`):**
   ```powershell
   cd W:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m uvicorn app.exotel_gateway:app --host 127.0.0.1 --port 8001 --no-access-log
   ```
4. **ngrok Static Public Tunnel (HTTP inspection disabled):**
   ```powershell
   ngrok http 127.0.0.1:8001 --url https://tablet-sharply-justness.ngrok-free.dev --inspect=false
   ```
5. **Frontend Web/PWA (`5173`):**
   ```powershell
   cd W:\Projects\polam-raksha\frontend
   npm run dev -- --port 5173
   ```
