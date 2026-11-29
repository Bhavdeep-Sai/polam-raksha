# PolamRaksha — Complete Exotel Farmer IVR Flow Configuration Guide

This guide documents the complete **Static Gather + Synchronous Passthru + Switch Case + Dynamic Audio** flow for all Farmer Main Menu options (`1` Sell Produce, `2` Auction & Order Status, `3` Approve Buyer Offer, `4` Change Reserve Price, `5` Cancel Listing, `0` Help).

---

## 1. Webhook URLs (Replace `<TUNNEL_OR_API_URL>` and `<IVR_WEBHOOK_SECRET>`)

- **Passthru Input Processor (`GET`):**
  `https://<TUNNEL_OR_API_URL>/api/v1/ivr/exotel/passthru?token=<IVR_WEBHOOK_SECRET>`
- **Dynamic Audio Greeting URL (`GET` / `HEAD`, `text/plain`):**
  `https://<TUNNEL_OR_API_URL>/api/v1/ivr/exotel/audio-prompt?token=<IVR_WEBHOOK_SECRET>`
- **Switch Case State Router (`GET`, `text/plain` JSON):**
  `https://<TUNNEL_OR_API_URL>/api/v1/ivr/exotel/switchcase?token=<IVR_WEBHOOK_SECRET>`

*(Keep `IVR_WEBHOOK_SECRET` in `.env`; never commit secrets.)*

---

## 2. Exact Switch Case Values

After every `Passthru` `200 OK` response, Exotel's **Switch Case** applet reads `{"select": "<VALUE>"}`:

| Branch Value | Meaning & Next Applet |
| --- | --- |
| `MAIN_MENU` | Authenticated or cancelled back to Main Menu → Play `main_menu.wav` Gather |
| `SELL_SELECT_CROP` | Option 1: Select Crop (`1=Tomato, 2=Onion, 3=Brinjal`) |
| `SELL_ENTER_QUANTITY` | Enter quantity in kg (`#`) |
| `SELL_ENTER_PRICE` | Enter minimum price in ₹/kg (`#`) |
| `SELL_SELECT_URGENCY` | Select urgency (`1=2h, 2=6h, 3=12h, 4=24h`) |
| `SELL_CONFIRM` | Read-back confirmation (`1=Confirm, 2=Edit Qty`) |
| `SELL_CREATED` | Listing persisted in MongoDB → Play `sell_created.wav` → Hangup |
| `STATUS_SELECT_LISTING` | Option 2 (multiple listings): Pick `1..9` → `AUCTION_STATUS` |
| `AUCTION_STATUS` | Option 2: Play Dynamic Audio Prompt (`audio-prompt`) → Hangup |
| `OFFER_SELECT` | Option 3 (multiple offers): Pick `1..9` → `OFFER_APPROVAL` |
| `OFFER_APPROVAL` | Option 3: Play Dynamic Audio Prompt + Gather (`1=Approve, 2=Reject`) |
| `OFFER_APPROVED` | Offer approved & orders created → Play `offer_approved.wav` → Hangup |
| `OFFER_REJECTED` | Offer rejected (audited) → Play `offer_rejected.wav` → Hangup |
| `NO_PENDING_OFFER` | No pending offers → Play `no_pending_offer.wav` → Hangup |
| `PRICE_SELECT_LISTING` | Option 4 (multiple editable listings): Pick `1..9` → `PRICE_ENTER_NEW` |
| `PRICE_ENTER_NEW` | Enter new ₹/kg (`#`) |
| `PRICE_CONFIRM` | Read-back confirmation (`1=Confirm, 2=Cancel`) |
| `PRICE_UPDATED` | Price updated in MongoDB → Play `price_updated.wav` → Hangup |
| `CANCEL_SELECT_LISTING` | Option 5 (multiple cancellable listings): Pick `1..9` → `CANCEL_CONFIRM` |
| `CANCEL_CONFIRM` | Confirmation (`1=Cancel uncommitted, 2=Keep`) |
| `LISTING_CANCELLED` | Uncommitted quantity cancelled → Play `listing_cancelled.wav` → Hangup |
| `NO_ACTIVE_LISTING` | No eligible listings → Play `no_active_listing.wav` → Hangup |
| `HELP` | Option 0 (valid `200 OK` selection) → Play `help.wav` → Hangup |

---

## 3. Sequential Exotel Applet Configuration

1. **Gather 1 — `AUTH_PIN` (Static Gather):**
   - Audio: `auth_pin.wav` | Max Digits: `6` | Finish Key: `#` | Timeout: `10s` | Repeat: `2`
   - Next → **Passthru 1** (`.../exotel/passthru?token=...`)
   - `200 OK` → **Gather 2 (`MAIN_MENU`)** | `302` → `invalid_input.wav` → Hangup
2. **Gather 2 — `MAIN_MENU` (Static Gather):**
   - Audio: `main_menu.wav` | Max Digits: `1` | Finish Key: `""` | Timeout: `10s` | Repeat: `2`
   - Next → **Passthru 2** (`.../exotel/passthru?token=...`)
   - `200 OK` → **Switch Case 1** (branches: `SELL_SELECT_CROP`, `STATUS_SELECT_LISTING`, `AUCTION_STATUS`, `OFFER_SELECT`, `OFFER_APPROVAL`, `NO_PENDING_OFFER`, `PRICE_SELECT_LISTING`, `PRICE_ENTER_NEW`, `CANCEL_SELECT_LISTING`, `CANCEL_CONFIRM`, `NO_ACTIVE_LISTING`, `HELP`)
   - `302` → `invalid_input.wav` → Hangup
3. **Option 1 Branch (`SELL_*`):**
   - Static Gather (Crop, max `1`, finish `""`) → Passthru (`200` → Qty, `302` → Error)
   - Static Gather (Qty, max `5`, finish `#`) → Passthru (`200` → Price)
   - Static Gather (Price, max `5`, finish `#`) → Passthru (`200` → Urgency)
   - Static Gather (Urgency, max `1`, finish `""`) → Passthru (`200` → Confirm)
   - Static Gather (Confirm `1`/`2`, max `1`, finish `""`) → Passthru (`200` → Switch Case: `SELL_CREATED` → `sell_created.wav` + Hangup; `SELL_ENTER_QUANTITY` → Edit Qty)
4. **Option 2 Branch (`AUCTION_STATUS`):**
   - If `STATUS_SELECT_LISTING`: Static Gather (max `1`, finish `""`) → Passthru → `AUCTION_STATUS`
   - Greeting (Dynamic Audio URL: `.../exotel/audio-prompt?token=...`) → Hangup
5. **Option 3 Branch (`OFFER_APPROVAL`):**
   - If `OFFER_SELECT`: Static Gather (max `1`, finish `""`) → Passthru → `OFFER_APPROVAL`
   - Greeting (Dynamic Audio URL: `.../exotel/audio-prompt?token=...`) → Static Gather (`offer_approval.wav`, max `1`, finish `""`) → Passthru → Switch Case (`OFFER_APPROVED` / `OFFER_REJECTED`) → Play clip → Hangup
6. **Option 4 Branch (`PRICE_*`):**
   - If `PRICE_SELECT_LISTING`: Static Gather (max `1`, finish `""`) → Passthru → `PRICE_ENTER_NEW`
   - Static Gather (`price_enter_new.wav`, max `5`, finish `#`) → Passthru → `PRICE_CONFIRM`
   - Static Gather (`price_confirm.wav`, max `1`, finish `""`) → Passthru → Switch Case (`PRICE_UPDATED` → `price_updated.wav` + Hangup; `MAIN_MENU` → Hangup)
7. **Option 5 Branch (`CANCEL_*`):**
   - If `CANCEL_SELECT_LISTING`: Static Gather (max `1`, finish `""`) → Passthru → `CANCEL_CONFIRM`
   - Static Gather (`cancel_confirm.wav`, max `1`, finish `""`) → Passthru → Switch Case (`LISTING_CANCELLED` → `listing_cancelled.wav` + Hangup; `MAIN_MENU` → Hangup)
8. **Option 0 Branch (`HELP`):**
   - Greeting (`help.wav`) → Hangup.

---

## 4. Automated Telugu Audio Generation & Dynamic Composition

PolamRaksha generates and caches all reusable Telugu 8 kHz, mono, 16-bit PCM WAV clips locally (no live-call external TTS dependency, no paid subscription):

1. **Install optional TTS tooling (one-time):**
   ```powershell
   uv pip install --python backend\.venv\Scripts\python.exe edge-tts av
   ```
2. **Generate missing Telugu WAV clips (prompts, crops, labels, statuses, numbers):**
   ```powershell
   cd backend
   .venv\Scripts\python.exe scripts\generate_telugu_audio.py
   .venv\Scripts\python.exe scripts\generate_telugu_audio.py --check
   ```
3. **Dynamic Greeting URL in Exotel:**
   - Configure Dynamic Greeting URL for `AUCTION_STATUS`, `STATUS_SELECT_LISTING`, `OFFER_SELECT`, `OFFER_APPROVAL`, `PRICE_SELECT_LISTING`, `PRICE_CONFIRM`, `CANCEL_SELECT_LISTING`, `CANCEL_CONFIRM`, and `SELL_CONFIRM` to:
     `https://tablet-sharply-justness.ngrok-free.dev/api/v1/ivr/exotel/audio-prompt?token=<IVR_WEBHOOK_SECRET>`
   - The backend composes a single personalized 8 kHz mono 16-bit PCM WAV from the farmer's live MongoDB records and returns a short-lived HMAC-signed HTTPS URL (`/api/v1/ivr/exotel/dynamic-audio/<clip_id>.wav?sid=...&exp=...&sig=...`) with exact `Content-Type: text/plain`.

---

## 5. Live Phone Testing Checklist

- **Option 2:** Call → PIN `#` → `2` → (if >1 listing, press `1`) → verify status audio plays.
- **Option 3:** Ensure an unapproved `SOLVED` `AllocationRun` exists → Call → PIN `#` → `3` → `1` (Approve) → verify `Order` created in MongoDB and visible in Farmer/Buyer dashboards.
- **Option 4:** Call → PIN `#` → `4` → (pick listing if >1) → enter `32#` → press `1` → verify floor price updated to ₹32/kg on Farmer Dashboard.
- **Option 5:** Call → PIN `#` → `5` → (pick listing if >1) → press `1` → verify uncommitted listing cancelled while committed orders remain untouched.
- **Option 0:** Call → PIN `#` → `0` → verify `help.wav` plays without error.
