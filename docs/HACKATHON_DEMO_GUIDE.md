# PolamRaksha (పొలంరక్ష) — SolveX 2026 Hackathon Demo Guide

**Tagline:** *Every harvest deserves a market. Every farmer deserves access.*  
**Team:** 404 Creeper — The Apollo University

---

## 1. Required Services & Startup

PolamRaksha runs as a 5-service local stack backed by a MongoDB replica set:

### Option A — One-Command Startup (Recommended)
```powershell
cd W:\Projects\polam-raksha
.\scripts\start-dev.ps1
```
To stop only the PolamRaksha windows safely without touching MongoDB data:
```powershell
.\scripts\stop-dev.ps1
```

### Option B — Manual Five-Terminal Startup
1. **Terminal 1 — MongoDB & Main FastAPI Backend (`:8000`):**
   ```powershell
   cd W:\Projects\polam-raksha
   docker compose up -d mongo
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Terminal 2 — Persistent Background Worker:**
   ```powershell
   cd W:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m app.workers.runner
   ```
3. **Terminal 3 — Restricted Exotel Gateway (`:8001`):**
   ```powershell
   cd W:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m uvicorn app.exotel_gateway:app --host 127.0.0.1 --port 8001 --no-access-log
   ```
4. **Terminal 4 — Permanent ngrok Tunnel:**
   ```powershell
   ngrok http 127.0.0.1:8001 --url https://tablet-sharply-justness.ngrok-free.dev --inspect=false
   ```
5. **Terminal 5 — Vite Frontend (`:5173`):**
   ```powershell
   cd W:\Projects\polam-raksha\frontend
   npm run dev -- --port 5173
   ```

---

## 2. Demo Scenario A — Complete Multi-Buyer Lifecycle (100 kg Tomato)
1. **Landing Page (`/`):** Switch between **English**, **తెలుగు**, **हिन्दी**, and **தமிழ்** to demonstrate full localization and mobile responsiveness.
2. **Farmer Listing (`/farmer`):**
   - Register/login as a Farmer and submit a **100 kg Tomato** listing with reserve price **₹20/kg**, urgency **Within 24h**, farm-gate pickup (`BUYER_PICKUP`).
   - Show the **Edit Reserve Price** and **View Live Bids** controls.
3. **Buyer Marketplace & Bidding (`/buyer`):**
   - Filter by crop (`Tomato`), location, max reserve price, or min quantity.
   - **Buyer A** bids **60 kg @ ₹24/kg**; **Buyer B** bids **40 kg @ ₹22/kg** (with standby consent).
4. **OR-Tools CP-SAT Allocation (`/farmer/offers`):**
   - Run **Revenue-First** allocation.
   - Show the explainable breakdown: **100 kg allocated**, **₹2,320 potential farm-gate revenue**, **₹0 transportation deducted from farmer proceeds**, and two distinct buyer allocations.
   - Farmer clicks **Approve Proposal** → creates two `PENDING_CONFIRMATION` orders.
5. **Buyer Confirmation, Collection & Direct Payment (`/buyer/orders` → `/farmer/orders`):**
   - Buyer A & Buyer B click **Confirm Pickup**.
   - Farmer records collection (kg) and acknowledges self-reported UPI/Cash payment.

---

## 3. Demo Scenario B — Cancellation & Automatic Standby Recovery
1. On an active confirmed multi-buyer order, Buyer A clicks **Cancel Order** with a reason.
2. Show that **only Buyer A's affected quantity** enters recovery while Buyer B's confirmed order remains untouched.
3. Show the **Recovery Dashboard** (`/admin/recovery`) and standby buyer recovery allocation requiring fresh buyer confirmation without extending the original spoilage deadline.

---

## 4. Demo Scenario C — Operator-Assisted Farmer Access
1. Login as **Operator** (`/operator`).
2. Select an assigned farmer (`Currently Assisting Farmer` banner).
3. Create an assisted listing, edit uncommitted reserve price, or approve/reject an allocation proposal with the explicit farmer consent checkbox.
4. Inspect `/operator/orders` and `/operator/history` (showing farmer attribution and IST timestamps).

---

## 5. Demo Scenario D — Administrator Oversight (`/admin`)
1. Inspect real MongoDB counts on `/admin` (farmers, buyers, verified buyers, active auctions, collected kg, reported payments, worker & integration health).
2. Inspect `/admin/auctions`, `/admin/failed-collections` (distinct classifications), `/admin/recovery`, `/admin/crops` (add/edit/deactivate crop), and `/admin/audit` (IST timestamps).
3. Click the **Header Notification Bell** to demonstrate cross-role notifications and **Mark All Read**.

---

## 6. Demo Scenario E — Live Keypad-Phone IVR Verification (Manual Call)
1. Call the configured Exotel virtual number.
2. Authenticate using the test farmer PIN.
3. Press **1** (Sell Produce) → select Crop (**1 Tomato / 2 Onion / 3 Brinjal**) → enter kg → enter ₹/kg → select urgency → confirm.
4. Reload `/farmer` to show the newly persisted listing in MongoDB.
5. Call again and test **2** (Basic Produce Status) and **0** (Help).

---

## 7. Offline Presentation Fallback
- If venue Wi-Fi drops, the Vite PWA serves the cached application shell and displays an honest offline banner blocking time-sensitive bids/approvals so no user is misled.
- Automated Playwright E2E (`npx playwright test --workers=1`) and backend `pytest -v` can also be replayed locally against Docker MongoDB.
