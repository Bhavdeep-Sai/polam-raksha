# Exotel Hackathon IVR Flow Guide (`PolamRaksha IVR`)

**Exotel Application:** `PolamRaksha IVR`  
**App ID:** `1410291`  
**Primary Exophone:** `04045900062`  
**Account SID:** `polamraksha1` (`https://api.exotel.com`, Singapore)  
**Active Mode Flags (`.env`):**

```env
IVR_ADVANCED_FEATURES_ENABLED=false
IVR_DYNAMIC_AUDIO_ENABLED=false
```

---

## 1. Simplified Hackathon Main Menu

The active hackathon IVR exposes **3 options** (using Static Gather, Synchronous Passthru, and Switch Case — **no Dynamic Gather or Dynamic Greeting required**):

- **Press `1`** → Sell agricultural produce (`SELL_SELECT_CROP` → `SELL_ENTER_QUANTITY` → `SELL_ENTER_PRICE` → `SELL_SELECT_URGENCY` → `SELL_CONFIRM` → `SELL_CREATED`)
- **Press `2`** → Check produce status (`PRODUCE_ACTIVE`, `APPROVAL_PENDING`, `PRODUCE_ALLOCATED`, `PARTIALLY_ALLOCATED`, `PRODUCE_COMPLETED`, or `NO_ACTIVE_LISTING`)
- **Press `0`** → Help & assistance (`HELP`)

Options `3`, `4`, and `5` are disabled in the active hackathon menu while their full implementations remain preserved behind `IVR_ADVANCED_FEATURES_ENABLED=true` and `IVR_DYNAMIC_AUDIO_ENABLED=true`.

---

## 2. Webhook Endpoints (Restricted Exotel Gateway via Static ngrok Domain)

Run the restricted gateway on port `8001` and expose it via your assigned static ngrok domain (`--inspect=false` disables HTTP traffic capture of PINs and webhook tokens):

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.exotel_gateway:app --host 127.0.0.1 --port 8001 --no-access-log
ngrok http 127.0.0.1:8001 --url https://tablet-sharply-justness.ngrok-free.dev --inspect=false
```

*(Optional alternative: `cloudflared tunnel --url http://127.0.0.1:8001` if not using ngrok.)*

Configure all **7 Passthru applets** (PIN auth, Main Menu, Crop, Quantity, Price, Urgency, Confirmation) in Exotel to call:

- **Passthru URL (HTTP GET):**  
  `https://tablet-sharply-justness.ngrok-free.dev/api/v1/ivr/exotel/passthru?token=<IVR_WEBHOOK_SECRET>`
- **Choice A (HTTP 200):** Route to **Switch Case** reading `$.select`
- **Choice B (HTTP 302):** Route to `auth_failed.wav` / `invalid_input.wav` / `help.wav`

> Because `https://tablet-sharply-justness.ngrok-free.dev` is a static assigned ngrok development domain, restarting your computer, backend, or ngrok agent does **not** require updating Exotel URLs again unless you rotate `IVR_WEBHOOK_SECRET`.

---

## 3. Applet Connections & Switch Case Branches

### A. PIN Authentication
1. **Static Gather:** Play `auth_pin.wav` (`max_input_digits=6`, `finish_on_key=#`, `input_timeout=10`)
2. **Passthru (Synchronous):** `GET .../exotel/passthru?token=<IVR_WEBHOOK_SECRET>`
   - **200 OK** → Switch Case `MAIN_MENU`
   - **302** → Greeting (`auth_failed.wav`) → Hangup

### B. Main Menu Switch Case (`$.select == MAIN_MENU`)
1. **Static Gather:** Play `main_menu.wav` (`max_input_digits=1`, `finish_on_key=""`, `input_timeout=10`)
2. **Passthru (Synchronous):** `GET .../exotel/passthru?token=<IVR_WEBHOOK_SECRET>`
3. **Switch Case (`$.select`)** must handle these **8 branches**:

| Switch Case Value | Applet Flow |
| --- | --- |
| `SELL_SELECT_CROP` | Existing Sell Produce Gather + Passthru loop (`sell_select_crop.wav` → `sell_enter_quantity.wav` → `sell_enter_price.wav` → `sell_select_urgency.wav` → `sell_confirm.wav` → `sell_created.wav` → Hangup) |
| `PRODUCE_ACTIVE` | Static Greeting (`produce_active.wav`) → Hangup |
| `APPROVAL_PENDING` | Static Greeting (`approval_pending.wav`) → Hangup |
| `PRODUCE_ALLOCATED` | Static Greeting (`produce_allocated.wav`) → Hangup |
| `PARTIALLY_ALLOCATED` | Static Greeting (`partially_allocated.wav`) → Hangup |
| `PRODUCE_COMPLETED` | Static Greeting (`produce_completed.wav`) → Hangup |
| `NO_ACTIVE_LISTING` | Static Greeting (`no_active_listing.wav`) → Hangup |
| `HELP` | Static Greeting (`help.wav`) → Hangup |

---

## 4. Deterministic Option 2 Status Classification Rules

When the authenticated farmer presses `2`, [`_classify_farmer_account_status`](file:///w:/Projects/polam-raksha/backend/app/modules/ivr/state_machine.py#L144-L234) evaluates the farmer's MongoDB records in strict priority order:

1. **`APPROVAL_PENDING`**: Any non-expired listing (`spoilage_deadline_at > now`, status not `CANCELLED`/`EXPIRED`) has a non-cancelled auction with an unapproved `SOLVED` `AllocationRun` (`gross_revenue_paise > 0`). Buyer bids alone never trigger this.
2. **`PARTIALLY_ALLOCATED` / `PRODUCE_ALLOCATED`**: Any `CONFIRMED` or `IN_TRANSIT` `Order` (including recovery orders) exists for a non-cancelled listing:
   - `PARTIALLY_ALLOCATED` if any non-expired listing still has `available_quantity_grams > 0`.
   - `PRODUCE_ALLOCATED` if no uncommitted active quantity remains.
   - Farmer approval alone with only `PENDING_CONFIRMATION` (awaiting buyer confirmation) is never reported as `PRODUCE_ALLOCATED`.
3. **`PRODUCE_ACTIVE`**: Non-expired `ACTIVE` listing with `available_quantity_grams > 0`.
4. **`PRODUCE_COMPLETED`**: At least one `COLLECTED` order or `COMPLETED` listing exists, and no active/pending/allocated items remain (historical completions never override active listings).
5. **`NO_ACTIVE_LISTING`**: Default when no actionable listing or order exists (cancelled/expired listings are never reported active).

---

## 5. Required Prerecorded Telugu Audio (`8000 Hz, mono, 16-bit PCM WAV`)

All files are stored in `frontend/public/audio/te/` and verified at `8000 Hz, 1 channel, 16-bit PCM`:

- `auth_pin.wav`, `auth_failed.wav`, `invalid_input.wav`
- `main_menu.wav`
- `sell_select_crop.wav`, `sell_enter_quantity.wav`, `sell_enter_price.wav`, `sell_select_urgency.wav`, `sell_confirm.wav`, `sell_created.wav`
- `produce_active.wav`, `approval_pending.wav`, `produce_allocated.wav`, `partially_allocated.wav`, `produce_completed.wav`, `no_active_listing.wav`, `help.wav`

---

## 6. Live Phone Testing Checklist

1. **Sell Produce (`1`):** Call → PIN `#` → `1` → Crop (`1`/`2`/`3`) → Qty `#` → Price `#` → Urgency (`1`–`4`) → `1` Confirm → verify `sell_created.wav` plays and listing appears on Farmer & Buyer dashboards.
2. **Check Status (`2`):**
   - Active listing only → hears `produce_active.wav`.
   - After auction closes & OR-Tools solves → hears `approval_pending.wav`.
   - After farmer approves & buyer confirms (partial) → hears `partially_allocated.wav`.
   - After full allocation confirmed → hears `produce_allocated.wav`.
   - After collection completed → hears `produce_completed.wav`.
   - No active listings → hears `no_active_listing.wav`.
3. **Help (`0`):** Call → PIN `#` → `0` → hears `help.wav`.
