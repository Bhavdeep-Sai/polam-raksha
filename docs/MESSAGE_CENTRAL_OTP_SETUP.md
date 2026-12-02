# Message Central VerifyNow SMS OTP Integration & Demo Fallback

PolamRaksha uses **Message Central VerifyNow v3** (`https://cpaas.messagecentral.com`) as its primary SMS OTP provider for farmer and buyer registration, phone verification, and PIN resets, while keeping **Exotel** dedicated to telephone IVR accessibility.

---

## 1. Account Setup & Required Credentials

1. Sign up or log in to **Message Central** and open **VerifyNow**.
2. Note your **Customer ID** (`C-XXXXXXXXX`).
3. Obtain either:
   - Your **Customer ID**, **Email**, and **Account Password** (used by the backend to generate & refresh tokens via `GET /auth/v1/authentication/token` with Base64-encoded `key`), **OR**
   - A generated **Auth Token** (`MESSAGE_CENTRAL_AUTH_TOKEN`).
4. Keep all credentials in backend `.env` / Render environment variables only. Never expose credentials or `authToken` to the frontend.

---

## 2. Environment Configuration

```env
OTP_PROVIDER=message_central
MESSAGE_CENTRAL_BASE_URL=https://cpaas.messagecentral.com
MESSAGE_CENTRAL_CUSTOMER_ID=
MESSAGE_CENTRAL_EMAIL=
MESSAGE_CENTRAL_PASSWORD=
MESSAGE_CENTRAL_AUTH_TOKEN=
MESSAGE_CENTRAL_COUNTRY_CODE=91
MESSAGE_CENTRAL_TOKEN_TTL_SECONDS=3600

OTP_LENGTH=6
OTP_EXPIRY_SECONDS=600
OTP_RESEND_COOLDOWN_SECONDS=60
OTP_MAX_ATTEMPTS=5
OTP_PER_PHONE_MAX_REQUESTS=5
OTP_PER_IP_MAX_REQUESTS=20
OTP_DAILY_SMS_LIMIT=100

# Isolated Demo Fallback (for hackathon demo when SMS credits are exhausted)
OTP_DEMO_FALLBACK_ENABLED=false
OTP_DEMO_ALLOWED_NUMBERS=
```

### Startup Safety Validation

- In `APP_ENV=production`, setting `OTP_DEMO_FALLBACK_ENABLED=true` with an empty `OTP_DEMO_ALLOWED_NUMBERS` is **rejected at startup**.
- Screen-displayed demo OTPs are **strictly isolated** to the explicitly listed synthetic numbers in `OTP_DEMO_ALLOWED_NUMBERS`.

---

## 3. Authentication Modes

### Mode A — Real SMS Authentication (Primary)
1. User requests OTP (`POST /api/v1/auth/otp/request`).
2. Backend normalizes Indian mobile numbers (`98XXXXXXXX`, `098...`, `9198...`, `+9198...`) to `+91XXXXXXXXXX` (and 10-digit national format for Message Central).
3. Backend calls `POST /verification/v3/send` (`countryCode=91`, `flowType=SMS`, `otpLength=6`), stores the returned `verificationId` against the `PhoneOtpChallenge` document in MongoDB, and **never** returns the OTP to the frontend.
4. User enters the 6-digit SMS code. Backend calls `GET /verification/v3/validateOtp` and succeeds **only** when `responseCode == 200` and `data.verificationStatus == "VERIFICATION_COMPLETED"`.

### Mode B — Isolated Demo OTP Fallback (Credit-Exhausted Demo)
- Activated **only** when:
  1. `OTP_DEMO_FALLBACK_ENABLED=true`,
  2. The requested mobile number is in `OTP_DEMO_ALLOWED_NUMBERS`, and
  3. Message Central explicitly confirms account SMS balance/credits are exhausted (e.g., HTTP `402` or balance/credit/quota exhaustion response).
- Generates a cryptographically secure 6-digit OTP (`secrets`), stores **only** its Argon2 hash in MongoDB, enforces expiry, attempt limits (`5`), and single-use `consumed_at`, and displays a clearly labeled **Demo OTP Mode** badge in the UI.
- Never triggers on wrong OTP (`702`), expired OTP (`705`), max attempts (`800` rate limit), or network errors.

### Mode C — Genuine Accounts During SMS Unavailability
- If SMS is unavailable or credits are exhausted for any **non-demo** mobile number:
  - Returns `503 otp_delivery_unavailable` with a clear message.
  - Never displays an OTP on screen and never marks a genuine phone number as verified via fallback.
  - Existing users can continue signing in via **Phone + PIN** (`/api/v1/auth/pin-login`).

---

## 4. Credit Conservation

To protect testing credits (e.g., ₹9.70 free balance):
- **60-second resend cooldown** per `(phone_number, purpose)`.
- **Per-phone limit** (`5` requests / 10 min) and **per-IP limit** (`20` requests / 10 min).
- **Daily global SMS cap** (`OTP_DAILY_SMS_LIMIT=100` / 24h) enforced in MongoDB.
- **Active challenge reuse** when Message Central returns `506 REQUEST_ALREADY_EXISTS` with an active `verificationId`.

---

## 5. Error Handling Matrix

| Provider Code | Meaning | Backend Behavior |
| --- | --- | --- |
| `200` + `VERIFICATION_COMPLETED` | Verified | Marks challenge verified/consumed |
| `506` (`REQUEST_ALREADY_EXISTS`) | Active OTP exists | Reuses active `verificationId` if present |
| `702` (`WRONG_OTP_PROVIDED`) | Incorrect code | `401 invalid_otp`, increments `attempts` |
| `705` (`VERIFICATION_EXPIRED`) | Expired | `400 otp_expired` |
| `703` (`ALREADY_VERIFIED`) | Replayed | `400 otp_already_used` |
| `505` (`INVALID_VERIFICATION_ID`) | Unknown session | `400 otp_not_found` |
| `800` (`MAXIMUM_LIMIT_REACHED`) | Rate/attempt limit or exhausted balance | Checks message semantics: balance keywords → Mode B (demo only) / Mode C (`503`); otherwise `429 otp_attempts_exceeded` |
| `400`, `500`, `501`, `511`, `700` | Bad request / auth / failure | `400` or `503` (never silently bypassed) |

---

## 6. Manual Verification Checklist

1. Configure `OTP_PROVIDER=message_central` and credentials in `.env`.
2. Start backend (`uvicorn app.main:app --port 8000`) and frontend (`npm run dev`).
3. Open `/register`, enter an authorized test mobile number, click **Send OTP**, confirm real SMS arrives and `dev_otp_preview` is `null`.
4. Enter an incorrect 6-digit code → verify `401 invalid_otp`.
5. Enter the real 6-digit SMS code → verify `201 Created` and `is_phone_verified: true`.

---

## 7. Production Security Limitations

- `OTP_DEMO_FALLBACK_ENABLED` should remain `false` in real production deployments. If enabled for a public hackathon demo, restrict `OTP_DEMO_ALLOWED_NUMBERS` strictly to synthetic test numbers that are never used by real farmers, buyers, operators, or admins.
- In-memory token caching is per-process; if running multiple backend workers, each worker caches its own Message Central token safely via `asyncio.Lock`.
