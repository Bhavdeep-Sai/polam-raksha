# PolamRaksha — Exotel Dynamic IVR & Live Telephone Setup Guide

This is the single authoritative guide for connecting **Exotel (Singapore region, `api.exotel.com`, Account SID `polamraksha1`)** to PolamRaksha's production IVR state machine without exposing the development API to the public internet.

---

## 1. Exact `.env` Variables (Keep Secrets Private)

Add these to your local `.env` (never commit real secrets). Keep `OTP_PROVIDER=local_dev` and SMS Sender/DLT fields empty until DLT approval completes:

```env
# Webhook shared secret (generate: python -c "import secrets; print(secrets.token_hex(24))")
IVR_WEBHOOK_SECRET=<your-strong-random-webhook-secret>

# Exotel Account & Singapore Region
EXOTEL_ACCOUNT_SID=polamraksha1
EXOTEL_APP_ID=1410291
EXOTEL_EXOPHONE=04045900062
EXOTEL_REGION=singapore
EXOTEL_SUBDOMAIN=api.exotel.com
EXOTEL_API_KEY=<your-exotel-api-key>
EXOTEL_API_TOKEN=<your-exotel-api-token>

# SMS / DLT (leave empty until TRAI DLT + Sender ID are approved)
OTP_PROVIDER=local_dev
EXOTEL_SENDER_ID=
EXOTEL_DLT_ENTITY_ID=
EXOTEL_DLT_OTP_TEMPLATE_ID=
```

---

## 2. Secure Local Testing Commands (Windows PowerShell)

Never expose port `8000` (the full dev API) to Cloudflare Tunnel. Instead, run the restricted **`app.exotel_gateway`** on `127.0.0.1:8001` — it exposes **only** `/health`, `/api/v1/ivr/exotel/*`, and `/api/v1/ivr/audio/*` (no `/docs`, `/auth/*`, `/admin/*`, or `/demo/*`).

1. **Terminal 1 — MongoDB + Main Backend (for buyer/farmer web dashboard):**
   ```powershell
   docker compose up -d mongo
   cd w:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Terminal 2 — Background Worker:**
   ```powershell
   cd w:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m app.workers.runner
   ```
3. **Terminal 3 — Restricted Exotel Webhook Gateway (port `8001`):**
   ```powershell
   cd w:\Projects\polam-raksha\backend
   .\.venv\Scripts\python.exe -m uvicorn app.exotel_gateway:app --host 127.0.0.1 --port 8001 --no-access-log
   ```
   *(Using `--no-access-log` prevents Uvicorn from logging raw query-string URLs; all application logs also pass through `mask_sensitive_text`.)*
4. **Terminal 4 — Cloudflare Tunnel (HTTPS to `127.0.0.1:8001` only):**
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8001
   ```
   Copy the generated `https://<random>.trycloudflare.com` URL.
5. **Terminal 5 — Frontend Web Dashboard (to observe live listings as buyer/farmer):**
   ```powershell
   cd w:\Projects\polam-raksha\frontend
   npm run dev -- --port 5173
   ```

---

## 3. Webhook URLs (Replace `<TUNNEL_URL>` and `<IVR_WEBHOOK_SECRET>`)

- **Gather Dynamic Config (`GET`):**
  `https://<TUNNEL_URL>/api/v1/ivr/exotel/gather?token=<IVR_WEBHOOK_SECRET>`
- **Passthru Input Processor (`GET` / `POST`):**
  `https://<TUNNEL_URL>/api/v1/ivr/exotel/passthru?token=<IVR_WEBHOOK_SECRET>`
- **Switchcase State Router (`GET` / `POST`):**
  `https://<TUNNEL_URL>/api/v1/ivr/exotel/switchcase?token=<IVR_WEBHOOK_SECRET>`
- **Dynamic Audio URL Playback (`GET` / `HEAD`):**
  `https://<TUNNEL_URL>/api/v1/ivr/exotel/audio-prompt?token=<IVR_WEBHOOK_SECRET>`

> **Security Note on Query-String Secrets:** Exotel Passthru/Gather does not send a native HMAC header. Passing `?token=<IVR_WEBHOOK_SECRET>` over HTTPS encrypts the token in transit, and our backend masks `token=`/`digits=` in application logs, while `--no-access-log` prevents reverse-proxy/uvicorn query-string logging. Always rotate `IVR_WEBHOOK_SECRET` after tunnel testing.

---

## 4. Telugu Audio Files (8 kHz, Mono, 16-bit PCM WAV)

Place all WAV files in `frontend/public/audio/te/`. Do **not** use Exotel's English TTS for Telugu prompts. Currently present: `welcome.wav`, `menu.wav`, `confirm.wav`, `help.wav`.

| Filename | Telugu Script | Transliteration | Purpose / IVR State |
| --- | --- | --- | --- |
| `auth_pin.wav` | నమస్కారం. పొలంరక్షకు స్వాగతం. మీ 4 నుండి 6 అంకెల పిన్ నొక్కి హ్యాష్ నొక్కండి. | Namaskaram. PolamRakshaku swagatham. Mee 4 nundi 6 ankela PIN nokki hash nokkandi. | `AUTH_PIN` |
| `main_menu.wav` | పంట అమ్మడానికి 1, వేలం స్థితికి 2, ఆఫర్ ఆమోదానికి 3, ధర మార్చడానికి 4, రద్దుకు 5, సహాయానికి 0 నొక్కండి. | Panta ammadaniki 1, velam sthitiki 2, offer amodaniki 3... | `MAIN_MENU` |
| `sell_select_crop.wav` | టమాటాకు 1, ఉల్లిపాయకు 2, వంకాయకు 3 నొక్కండి. | Tomatoku 1, ullipayaku 2, vankayaku 3 nokkandi. | `SELL_SELECT_CROP` |
| `sell_enter_quantity.wav` | కిలోగ్రాములలో పరిమాణం నొక్కి హ్యాష్ నొక్కండి. | Kilogramulalo parimanam nokki hash nokkandi. | `SELL_ENTER_QUANTITY` |
| `sell_enter_price.wav` | కిలోకు కనీస ధర రూపాయలలో నొక్కి హ్యాష్ నొక్కండి. | Kiloku kanisa dhara rupayalalo nokki hash nokkandi. | `SELL_ENTER_PRICE` |
| `sell_select_urgency.wav` | 2 గంటల్లో 1, 6 గంటల్లో 2, 12 గంటల్లో 3, 24 గంటల్లో 4 నొక్కండి. | 2 gantallo 1, 6 gantallo 2, 12 gantallo 3, 24 gantallo 4 nokkandi. | `SELL_SELECT_URGENCY` |
| `sell_confirm.wav` | వివరాలను నిర్ధారించడానికి 1 నొక్కండి. మార్చడానికి 2 నొక్కండి. | Vivaralanu nirdharinchadaniki 1 nokkandi. Marchadaniki 2 nokkandi. | `SELL_CONFIRM` |
| `sell_created.wav` | మీ పంట జాబితా నమోదైంది. వేలం ప్రారంభమైంది. | Mee panta jabita namodaindi. Velam prarambhamaindi. | `SELL_CREATED` |
| `auction_status.wav` | మీ పంట వేలం మరియు ఆర్డర్ స్థితి వినండి. | Mee panta velam mariyu order sthithi vinandi. | `AUCTION_STATUS` |
| `offer_approval.wav` | కొనుగోలు ఆఫర్ ఆమోదించడానికి 1, తిరస్కరించడానికి 2 నొక్కండి. | Konugolu offer amodinchadaniki 1, tiraskarinchadaniki 2 nokkandi. | `OFFER_APPROVAL` |
| `offer_approved.wav` | ఆఫర్ ఆమోదించబడింది. ఆర్డర్ సృష్టించబడింది. | Offer amodinchabadindi. Order srushtinchabadindi. | `OFFER_APPROVED` |
| `no_pending_offer.wav` | ప్రస్తుతం ఆమోదించాల్సిన ఆఫర్లు లేవు. | Prasthutam amodinchalsina offerlu levu. | `NO_PENDING_OFFER` |
| `invalid_input.wav` | తప్పు ఎంపిక. దయచేసి మళ్లీ ప్రయత్నించండి. | Tappu empika. Dayachesi malli prayatninchandi. | `INVALID_INPUT` |
| `session_expired.wav` | సెషన్ ముగిసింది. దయచేసి మళ్లీ కాల్ చేయండి. | Session mugisindi. Dayachesi malli call cheyandi. | `EXPIRED` |
| `num_0.wav` .. `num_1000.wav` | సున్నా, ఒకటి.. ఇరవై, ముప్పై.. వంద, వెయ్యి | Telugu digits 0-20, 30..90, 100, 1000 | Dynamic read-back via `audio-prompt` |

*(If any prompt `.wav` file is not yet uploaded, `resolve_exotel_audio_url` falls back cleanly to your existing `menu.wav` / `welcome.wav` so calls never fail with HTTP 404.)*

---

## 5. Exotel App Bazaar Call-Flow Configuration (Duplicate Static Flow First!)

Preserve your working static 5-option IVR flow as a fallback. Duplicate it as **`PolamRaksha-Dynamic-Test`** and configure this **finite** Exotel applet chain (Exotel flows are acyclic/finite per call; each Gather -> Passthru advances the `IvrSession` in MongoDB):

```mermaid
flowchart LR
  Call["Incoming Call (Exophone)"] --> G1["1. Gather (AUTH_PIN: max 6, #)"]
  G1 --> P1["2. Passthru (Verify PIN)"]
  P1 -- "200 OK" --> G2["3. Gather (MAIN_MENU: 1 digit)"]
  P1 -- "302 Failure" --> H1["Greeting (Invalid PIN) -> Hangup"]
  G2 --> P2["4. Passthru (Route Choice)"]
  P2 -- "200 OK" --> SW["5. Switchcase (Select Branch)"]
  SW -- "SELL_SELECT_CROP" --> G3["6a. Gather Crop (1 digit)"] --> P3["Passthru Crop"] --> G4["Gather Qty (#)"] --> P4["Passthru Qty"] --> G5["Gather Price (#)"] --> P5["Passthru Price"] --> G6["Gather Urgency (1 digit)"] --> P6["Passthru Urgency"] --> G7["Gather Confirm (1/2)"] --> P7["Passthru Create Listing"] --> PlayOk["Greeting (sell_created.wav) -> Hangup"]
  SW -- "AUCTION_STATUS / OFFER_APPROVAL" --> PlayStat["Dynamic Audio Prompt -> Gather Confirm -> Passthru -> Hangup"]
```

| Step | Applet Type | HTTP Method & URL | Audio / Keypad Settings | Transitions |
| --- | --- | --- | --- | --- |
| 1 | **Gather** | `GET .../exotel/gather?token=...` (or static `auth_pin.wav`) | `max_input_digits: 6`, `finish_on_key: "#"`, `input_timeout: 10`, `repeat_menu: 2` | Next -> Step 2 (Passthru) |
| 2 | **Passthru** | `GET .../exotel/passthru?token=...` | Synchronous; `200 OK` = valid PIN | `200` -> Step 3; `302` -> Error Greeting + Hangup |
| 3 | **Gather** | Static `main_menu.wav` or `GET .../exotel/gather?token=...` | `max_input_digits: 1`, `finish_on_key: ""`, `input_timeout: 10` | Next -> Step 4 (Passthru) |
| 4 | **Passthru** | `GET .../exotel/passthru?token=...` | Synchronous; `200 OK` = `{"select": "<STATE>"}` | `200` -> Step 5 (Switchcase); `302` -> Help/Hangup |
| 5 | **Switchcase** | `GET .../exotel/switchcase?token=...` | Expects `text/plain` JSON `{"select":"..."}` | Branches: `SELL_SELECT_CROP`, `AUCTION_STATUS`, `OFFER_APPROVAL`, `HELP` |
| 6a–6e | **Gather + Passthru** | `GET .../exotel/passthru?token=...` | Crop (`1` digit), Qty (`#`), Price (`#`), Urgency (`1` digit), Confirm (`1`/`2`) | `200` -> Next Gather; final `200` -> `sell_created.wav` + Hangup |

> **Finite Flow Limitation:** Exotel App Bazaar flows do not support arbitrary unbounded loops back to `MAIN_MENU` inside a single Passthru without re-entering a Gather applet. Our finite chain completes 1 full produce registration (or 1 offer approval / status check) cleanly per call; the caller can dial again anytime and `IvrSession` resumes/starts cleanly.

---

## 6. Live Physical Call Milestone Verification

1. Ensure a test farmer exists in MongoDB with your calling phone number (`+91XXXXXXXXXX`) and known 4-digit PIN (register via `http://localhost:5173/register`).
2. Start Terminals 1–5 above and point Exotel App `1410291` (`PolamRaksha IVR`, Exophone `04045900062`) to the tunnel URL.
3. Call `04045900062` from your phone -> enter PIN `#` -> press `1` (Sell) -> `1` (Tomato) -> `50#` (50 kg) -> `25#` (₹25/kg) -> `3` (12h deadline) -> `1` (Confirm).
4. Verify the new 50 kg Tomato listing appears immediately in MongoDB and on the Buyer Dashboard at `http://localhost:5173/buyer`.

## 7. Exotel Trial Restrictions & Troubleshooting

- **Trial Call Duration / Whitelist:** Exotel trial accounts may restrict outbound calls to verified numbers and cap per-call duration; inbound calls to your Exophone work within remaining trial credits.
- **302 Failure Branch:** If Passthru jumps to Failure, verify `IVR_WEBHOOK_SECRET` matches `?token=...` in the URL, check `EXOTEL_ACCOUNT_SID=polamraksha1`, and confirm your calling phone number is registered with a valid PIN.
- **Audio Not Playing:** Ensure WAV files are strictly **8000 Hz, Mono, 16-bit PCM WAV** and accessible via `GET`/`HEAD` on `/api/v1/ivr/audio/te/<file>.wav` without auth.
