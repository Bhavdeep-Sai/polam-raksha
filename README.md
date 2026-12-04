<div align="center">

<img src="frontend/public/icons/icon-192.png" alt="PolamRaksha Logo" width="110" height="110" />

# PolamRaksha (పొలంరక్ష)

**Protecting Every Harvest. Connecting Every Farmer. Reducing Every Avoidable Loss.**  
*పంటకు రక్షణ, రైతుకు భరోసా.*

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![MongoDB](https://img.shields.io/badge/MongoDB-7%20Replica%20Set-47A248?logo=mongodb&logoColor=white)](https://www.mongodb.com/)
[![OR-Tools](https://img.shields.io/badge/Google%20OR--Tools-CP--SAT-4285F4)](https://developers.google.com/optimization)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-v4-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Status](https://img.shields.io/badge/Status-Hackathon%20MVP-205438)](#32-current-implementation-status)

An intelligent, inclusive agricultural surplus recovery and marketplace platform that connects farmers with buyers before unsold perishable produce loses its value — accessible via **Smartphone PWA**, **Keypad Phone Telugu IVR**, and **Assisted Operator Access**.

**SolveX Hackathon** · **Team 404 Creeper** · **The Apollo University**

[Quick Start](#25-complete-five-terminal-quick-start) · [Architecture](#16-system-architecture) · [API Reference](#19-backend-architecture-and-api-documentation) · [Exotel IVR](#20-complete-exotel-ivr-documentation) · [Testing](#28-testing-and-quality-assurance) · [Docs Index](#38-documentation-index)

</div>

---

## 2. Table of Contents

- [1. Project Overview](#polamraksha-పొలంరక్ష)
- [3. Hackathon Information](#3-hackathon-information)
- [4. Problem Statement](#4-problem-statement)
- [5. Motivation — Why PolamRaksha Exists](#5-motivation--why-polamraksha-exists)
- [6. Proposed Solution](#6-proposed-solution)
- [7. Who Is PolamRaksha For?](#7-who-is-polamraksha-for)
- [8. Three-Channel Accessibility Model](#8-three-channel-accessibility-model)
- [9. Complete Platform Features](#9-complete-platform-features)
- [10. Unique Selling Points and Innovation](#10-unique-selling-points-and-innovation)
- [11. Complete User Journey](#11-complete-user-journey)
- [12. Complete Marketplace Lifecycle](#12-complete-marketplace-lifecycle)
- [13. Intelligent Allocation Engine](#13-intelligent-allocation-engine)
- [14. Farmer Revenue Protection and Business Rules](#14-farmer-revenue-protection-and-business-rules)
- [15. Recovery and Reallocation System](#15-recovery-and-reallocation-system)
- [16. System Architecture](#16-system-architecture)
- [17. Technology Stack](#17-technology-stack)
- [18. Database Architecture](#18-database-architecture)
- [19. Backend Architecture and API Documentation](#19-backend-architecture-and-api-documentation)
- [20. Complete Exotel IVR Documentation](#20-complete-exotel-ivr-documentation)
- [21. Security, Privacy and Reliability](#21-security-privacy-and-reliability)
- [22. Multilingual Support and Accessibility](#22-multilingual-support-and-accessibility)
- [23. Project Directory Structure](#23-project-directory-structure)
- [24. Prerequisites and First-Time Setup](#24-prerequisites-and-first-time-setup)
- [25. Complete Five-Terminal Quick Start](#25-complete-five-terminal-quick-start)
- [26. Service URLs and Ports](#26-service-urls-and-ports)
- [27. Environment Variables](#27-environment-variables)
- [28. Testing and Quality Assurance](#28-testing-and-quality-assurance)
- [29. Demonstration Guide for Hackathon Judges](#29-demonstration-guide-for-hackathon-judges)
- [30. Screenshots and Product Preview](#30-screenshots-and-product-preview)
- [31. Deployment Architecture](#31-deployment-architecture)
- [32. Current Implementation Status](#32-current-implementation-status)
- [33. Challenges Faced and Solutions](#33-challenges-faced-and-solutions)
- [34. Social, Economic and Environmental Impact](#34-social-economic-and-environmental-impact)
- [35. Scalability and Sustainability](#35-scalability-and-sustainability)
- [36. Future Roadmap](#36-future-roadmap)
- [37. Troubleshooting Guide](#37-troubleshooting-guide)
- [38. Documentation Index](#38-documentation-index)
- [39. Team and Contributions](#39-team-and-contributions)
- [40. Contributing, License and Acknowledgements](#40-contributing-license-and-acknowledgements)
- [41. Conclusion and Project Vision](#41-conclusion-and-project-vision)

---

## 3. Hackathon Information

| Field | Details |
| --- | --- |
| **Hackathon** | SolveX |
| **Team Name** | 404 Creeper |
| **Institution** | The Apollo University |
| **Team Members** | Emparala Bhavdeep Sai, Kalluri Vaishnavi |
| **Domain** | Agritech / Inclusive Surplus Recovery Marketplace |
| **Hackathon Objectives** | Deliver a reliable, accessible, free-tier-compatible agricultural surplus marketplace supporting Smartphone/Web, Keypad Phone (Telugu IVR), and Assisted Operator channels backed by real database operations. |

> **Note on Official Problem Statement Identifier:** No official problem statement ID or verbatim prompt file is stored in the repository; therefore, no identifier or judging rubric is fabricated here. Section 4 documents the real-world problem and our interpretation.

---

## 4. Problem Statement

### Real-World Agricultural Problem

A farmer can invest months of labor, water, fertilizer, and capital into cultivating a crop — only to lose the harvest after picking because buyers are not found before spoilage. Across fragmented rural supply chains, perishable crops (such as tomatoes, onions, and brinjals) face severe time pressure:

- **Unsold Agricultural Produce & Short Shelf Life:** Perishable crops deteriorate within hours or days if not collected promptly.
- **Lack of Immediate Buyer Connectivity:** Farmers often rely on a single local intermediary or physical mandi trip without visibility into nearby retail, wholesale, or institutional buyers.
- **Unfavorable Distress Pricing:** Under spoilage pressure, farmers are forced to accept distress prices below fair farm-gate value.
- **Collection & Transportation Uncertainty:** Uncertainty around pickup timing and buyer cancellations leaves committed produce stranded.
- **Digital Exclusion:** Conventional agritech apps assume every farmer owns a smartphone, has reliable mobile data, and reads English — excluding keypad-phone users and non-digital farmers.

### Why It Matters

- **Economically:** Unsold or distress-sold produce directly erodes farmer income and discourages future cultivation.
- **Socially:** Excluding keypad-phone farmers widens the urban–rural digital divide.
- **Environmentally:** Avoidable post-harvest loss wastes the water, soil nutrients, and energy invested in growing the crop (FAO estimates significant global post-harvest food loss occurs between harvest and retail; see [FAO Food Loss and Waste](https://www.fao.org/food-loss-and-food-waste/flw-data)).

---

## 5. Motivation — Why PolamRaksha Exists

Technology in agriculture should never exclude farmers based on **smartphone ownership, internet access, digital literacy, language, farm size, or geographical location**.

PolamRaksha is built for **farmers of all scales** — small, marginal, medium, and large-scale — because surplus recovery and deadline-aware buyer matching matter across every farm size. Accessibility is not an optional add-on: the exact same marketplace services power the Smartphone PWA, the Telugu Keypad IVR, and Assisted Operator workflows.

---

## 6. Proposed Solution

In simple terms, PolamRaksha works as a **deadline-aware, farmer-protected agricultural auction and allocation platform**:

1. **List Produce:** A farmer (via Smartphone PWA, Telugu telephone call, or Authorized Operator) lists crop type, available quantity, minimum acceptable farm-gate price per kg, and collection urgency.
2. **Connect Buyers:** Active listings are immediately visible to verified and registered buyers with approximate location (protecting farmer PII).
3. **Collect Competing Bids:** Buyers submit farm-gate bids specifying price per kg, minimum/maximum quantity, and collection ETA, while accepting buyer-arranged transportation.
4. **Evaluate Feasibility:** Before auction close, bounded soft-closing prevents last-second sniping without violating spoilage deadlines.
5. **Optimize Multi-Buyer Allocation:** Google OR-Tools CP-SAT selects the optimal combination of buyers respecting reserve price, inventory, MOQ, and collection deadlines.
6. **Protect Reserve Price:** No allocation can violate the farmer's minimum acceptable price per kg.
7. **Farmer Approval:** The farmer (or authorized operator with recorded consent) reviews and explicitly approves or rejects the proposal.
8. **Fresh Buyer Confirmation:** Selected buyers must confirm their allocated pickup order.
9. **Buyer-Arranged Collection:** Buyers arrange and pay for transportation to collect produce before the deadline.
10. **Automatic Cancellation Recovery:** If a buyer cancels or misses confirmation, affected inventory is released and eligible standby/remaining demand can be recovered without disrupting other confirmed orders.

> PolamRaksha facilitates discovery, optimization, and order coordination; it **does not guarantee** that every listing will receive eligible bids or be sold.

```mermaid
flowchart LR
    F["Farmer (PWA / IVR / Operator)"] --> L["Create Listing + Reserve Price"]
    L --> A["Live Auction (Soft-Close Bounded)"]
    B["Competing Buyers (Farm-Gate Bids + ETA)"] --> A
    A --> S["OR-Tools CP-SAT Allocation Proposal"]
    S --> FA{"Farmer Approval"}
    FA -->|Approved| BC{"Buyer Confirmation"}
    FA -->|Rejected| R["Inventory Stays Available"]
    BC -->|Confirmed| C["Buyer-Arranged Pickup & Collection"]
    BC -->|Cancelled / Timeout| REC["Automatic Recovery Engine"]
    REC --> S
    C --> P["Direct Farmer-Buyer Payment Reporting"]
```

---

## 7. Who Is PolamRaksha For?

| Stakeholder | Who They Are | Problems Faced | How PolamRaksha Helps |
| --- | --- | --- | --- |
| **Farmers** | Small, marginal, medium, and large-scale farmers with perishable or surplus crops; smartphone, keypad-phone, and offline farmers | Unsold crops, short shelf life, distress pricing, lack of buyer visibility, digital exclusion | Reserve price protection, multi-buyer matching, Telugu IVR & assisted access, zero transport deduction from produce price |
| **Buyers** | Retail vendors, wholesalers, restaurants, hotels, institutional kitchens, food processors, procurement businesses | Fragmented sourcing, uncertain availability, rigid lot sizes | Searchable marketplace, partial-quantity bidding, transparent auction rules, reliability tracking |
| **Assisted Access Operators** | Authorized community operators or FPO representatives | Farmers without phones need trustworthy, auditable help | Consent-recorded onboarding, assisted listing creation, printable receipts, full audit trail |
| **Administrators** | Platform administrators and operational support staff | Need oversight over users, crops, disputes, worker health | User/buyer verification, crop catalog management, audit logs, dispute resolution, system monitoring |

> No official government, MeeSeva, or FPO partnership is claimed; institutional integrations are documented strictly as future scaling opportunities.

---

## 8. Three-Channel Accessibility Model

PolamRaksha's core architectural innovation is that **all three channels invoke the exact same backend domain services**:

```mermaid
flowchart TB
    C1["Channel 1: Smartphone & Web PWA<br/>(React + i18next: TE / EN / HI / TA)"]
    C2["Channel 2: Keypad Phone IVR<br/>(Exotel Telugu Audio + DTMF + Static ngrok Domain)"]
    C3["Channel 3: Assisted Operator Access<br/>(Consent-Recorded Operator Portal + Printable Receipt)"]

    C1 -->|REST + WebSocket| API["FastAPI Modular Monolith (Port 8000)"]
    C2 -->|HTTPS Webhook| GW["Restricted Exotel Gateway (Port 8001)"]
    GW --> SM["IVR State Machine"]
    C3 -->|REST + RBAC| API

    SM --> SVC["Unified Domain Services<br/>(Auth, Listings, Auctions, Allocation, Orders)"]
    API --> SVC
    SVC --> DB[("MongoDB Replica Set")]
```

- **Channel 1 — Smartphone & Web PWA:** Full responsive experience for farmers, buyers, operators, and admins.
- **Channel 2 — Keypad Phone IVR (Exotel):** Ordinary phone call in Telugu using Static Gather, Synchronous Passthru, and Switch Case.
  - **Live-tested on real phone calls:** Incoming call connectivity, Telugu prerecorded audio, DTMF keypad input, PIN auth, crop selection, quantity, reserve price, deadline, confirmation, and live MongoDB listing/auction creation.
  - **Simplified Hackathon Menu (`1` Sell, `2` Check Status, `0` Help):** Option 2 (`PRODUCE_ACTIVE`, `APPROVAL_PENDING`, `PRODUCE_ALLOCATED`, `PARTIALLY_ALLOCATED`, `PRODUCE_COMPLETED`, `NO_ACTIVE_LISTING`) is implemented and automated-tested; live Exotel Switch Case verification is pending final dashboard wiring.
- **Channel 3 — Assisted Access:** Authorized `OPERATOR` accounts onboard no-phone farmers with explicit recorded consent (`IN_PERSON_VERBAL`, `KEYPAD_PIN`, `SIGNED_FORM`), register produce, and generate printable receipts.

---

## 9. Complete Platform Features

| Role / Area | Feature | Status |
| --- | --- | --- |
| **Farmer** | Phone + OTP + Argon2 PIN registration & login | Implemented & Automated Tests Passed |
| **Farmer** | Produce listing creation, crop catalog, urgency/deadline preview, photo upload (EXIF GPS stripped) | Implemented & Automated Tests Passed |
| **Farmer** | Live auction monitoring (WebSocket + polling fallback) & competing bid visibility | Implemented & Automated Tests Passed |
| **Farmer** | Reserve price modification (eligible uncommitted listings) & uncommitted cancellation | Implemented & Automated Tests Passed |
| **Farmer** | Allocation proposal review (Revenue-First / Rescue-First) & explicit approval/rejection | Implemented & Automated Tests Passed |
| **Farmer** | Order tracking, recovery visibility, direct payment reporting & acknowledgement, notifications | Implemented & Automated Tests Passed |
| **Buyer** | Registration, profile & admin verification status | Implemented & Automated Tests Passed |
| **Buyer** | Marketplace search & filtering (crop, location, price, quantity) + Leaflet map | Implemented & Automated Tests Passed |
| **Buyer** | Auction bidding & immutable bid revisions (qty range, farm-gate price, collection ETA, transport ack) | Implemented & Automated Tests Passed |
| **Buyer** | Fresh allocation confirmation, collection updates, cancellation, direct payment reporting, notifications | Implemented & Automated Tests Passed |
| **Operator** | Consent-recorded farmer onboarding, assisted listing creation, printable receipt, assigned overview | Implemented & Automated Tests Passed |
| **Admin** | User oversight, buyer verification, operator permission revocation, dispute resolution, audit logs, system/worker health, impact analytics | Implemented & Automated Tests Passed |
| **IVR (MVP)** | PIN auth + Option 1 Sell Produce (live-tested on Exotel); Option 2 DB-driven 6-state status + Option 0 Help (automated tests passed; live Exotel branch wiring pending) | Partially Live-Verified |
| **IVR (Advanced)** | Personalized dynamic Telugu audio composition, Options 3/4/5 (preserved behind `IVR_ADVANCED_FEATURES_ENABLED=false` & `IVR_DYNAMIC_AUDIO_ENABLED=false`) | Preserved for Future Scaling |
| **SMS OTP** | Real SMS OTP via **Message Central VerifyNow** (`OTP_PROVIDER=message_central`) with isolated Demo OTP Fallback (`OTP_DEMO_FALLBACK_ENABLED`) and PIN-login preservation (`Mode C`) | Integrated & Tested |

---

## 10. Unique Selling Points and Innovation

1. **Agricultural Surplus Recovery Focus:** Designed around perishable deadlines rather than open-ended classifieds.
2. **Multi-Buyer CP-SAT Allocation:** Combines multiple partial-quantity buyers to clear larger lots at optimal net value.
3. **Strict Farm-Gate Pricing:** Buyers arrange and pay for transportation; farmer reserve prices and agreed proceeds are never reduced by transport deductions.
4. **Revenue-First & Rescue-First Strategies:** Farmers/operators can prioritize maximum net value or maximum quantity rescued before spoilage.
5. **Automatic Cancellation Recovery:** Releases cancelled/unconfirmed order quantities and enables recovery without disturbing other confirmed buyers.
6. **Inclusive Three-Channel Access:** Smartphone PWA, Telugu Keypad IVR, and consent-audited Operator access share one authoritative backend.
7. **Zero-Cost Hackathon Architecture:** Built with open-source tooling and free-tier-compatible infrastructure.

---

## 11. Complete User Journey

```mermaid
flowchart TD
    subgraph S["Farmer (Smartphone PWA)"]
        S1["Register/Login (Phone+OTP+PIN)"] --> S2["Create Listing + Reserve Price"]
        S2 --> S3["Monitor Live Auction (WS)"]
        S3 --> S4["Approve OR-Tools Proposal"]
        S4 --> S5["Buyer Confirms & Collects"]
        S5 --> S6["Acknowledge Direct Payment"]
    end

    subgraph K["Farmer (Keypad Phone IVR)"]
        K1["Call Exotel Number"] --> K2["Enter 4-6 Digit PIN#"]
        K2 --> K3["Press 1: Crop -> Qty# -> Price# -> Urgency"]
        K3 --> K4["Press 1 to Confirm -> SELL_CREATED"]
        K4 --> K5["Call Later & Press 2 for DB Status"]
    end

    subgraph B["Buyer (Web / PWA)"]
        B1["Register/Login"] --> B2["Filter Marketplace & Map"]
        B2 --> B3["Place Farm-Gate Bid + ETA + Transport Ack"]
        B3 --> B4["Confirm Approved Allocation"]
        B4 --> B5["Arrange Pickup, Collect & Report Payment"]
    end
```

---

## 12. Complete Marketplace Lifecycle

```mermaid
sequenceDiagram
    actor Farmer
    actor Buyer
    participant API as FastAPI Backend
    participant Worker as Background Worker
    participant Solver as OR-Tools CP-SAT
    participant DB as MongoDB Replica Set

    Farmer->>API: Create Listing (Crop, Qty, Reserve Price, Urgency)
    API->>DB: Insert ProduceListing (ACTIVE) + Auction (OPEN)
    Buyer->>API: Submit / Revise Bid (Price >= Reserve, Qty Range, ETA)
    API->>DB: Insert immutable BidRevision + extend soft_close_at if near ends_at
    Worker->>DB: Poll due auctions -> Close Auction (CLOSED)
    Worker->>Solver: Run CP-SAT (REVENUE_FIRST / RESCUE_FIRST)
    Solver-->>Worker: Optimal/Feasible AllocationPlan
    Worker->>DB: Persist AllocationRun (SOLVED, is_approved=false)
    Farmer->>API: Approve AllocationRun
    API->>DB: Lock & revalidate inventory -> Create Order(s) (PENDING_CONFIRMATION)
    Buyer->>API: Confirm Order (CONFIRMED)
    Buyer->>Farmer: Arrange transport & collect produce
    Farmer->>API: Record Collection (COLLECTED) + Payment Ack
    Note over Buyer,DB: If Buyer cancels -> release inventory -> trigger recovery
```

---

## 13. Intelligent Allocation Engine

Implemented in [`backend/app/modules/allocation/solver.py`](backend/app/modules/allocation/solver.py) (`cp-sat-v1.0`) using **Google OR-Tools CP-SAT** (`ortools.sat.python.cp_model`), pure and framework-independent:

- **Units:** Integer **paise** for money and integer **1 kg (`1000 g`)** increments for allocation quantities (sub-kg remainders are explicitly tracked in `unallocated_quantity_grams`).
- **Inputs:** Available whole kilograms $A_{\text{kg}} = \lfloor \text{available quantity (g)} / 1000 \rfloor$ (from `available_quantity_grams`), reserve price $R$, and each eligible buyer offer $i \in E$ with unit bid price $p_i \ge R$, MOQ $l_i$, max quantity $u_i$, collection feasibility ($t_i \le T_{\text{hard}}$ for `estimated_collection_at <= hard_collection_deadline`), and reliability threshold. Under strict farm-gate pricing, farmer-paid transport deductions $v_i, f_i = 0$.
- **Decision Variables:** $y_i \in \lbrace 0, 1 \rbrace$ (buyer selected) and $q_i \in \mathbb{Z}_{\ge 0}$ (kg allocated to buyer $i$).
- **Constraints:**
  - Linking & MOQ/Cap: $l_i \cdot y_i \le q_i \le u_i \cdot y_i \quad \forall i \in E$
  - Inventory Cap: $\sum_{i \in E} q_i \le A_{\text{kg}}$
- **Lexicographic Objectives:**
  - `REVENUE_FIRST`: (1) Maximize net revenue $\sum (p_i - v_i) q_i - f_i y_i$, (2) Maximize allocated kg $\sum q_i$, (3) Maximize reliability-weighted quantity $\sum r_i \cdot q_i$ (where $r_i$ is `reliability_score`).
  - `RESCUE_FIRST`: (1) Maximize allocated kg $\sum q_i$, (2) Maximize net revenue, (3) Maximize reliability-weighted quantity.

### Why Optimization Beats Single-Winner Selection (Illustrative Example)

Suppose a farmer has **100 kg** of Tomatoes (reserve ₹20/kg):
- Buyer A bids **₹28/kg** for **60 kg max**.
- Buyer B bids **₹25/kg** for **40 kg max**.
- Buyer C bids **₹24/kg** for **100 kg**.

A naive "pick single highest bidder" rule sells only 60 kg to Buyer A (₹1,680) and strands 40 kg to spoil. OR-Tools CP-SAT allocates **60 kg to Buyer A + 40 kg to Buyer B** = **100 kg cleared** for **₹2,680**.

> *Honest Solver Note:* `OPTIMAL` is reported only when CP-SAT proves optimality across all phases within the time limit; `FEASIBLE` or a constraint-safe greedy fallback (`used_fallback=True`) is used only if a time limit is hit, and `INFEASIBLE` if no valid combination exists.

---

## 14. Farmer Revenue Protection and Business Rules

- **Reserve Price Floor:** Bids below `floor_price_paise_per_kg` are rejected at API and solver boundaries.
- **Strict Farm-Gate Pricing:** Buyers arrange and pay for transportation (`BUYER_PICKUP`); transport costs are never deducted from farmer proceeds.
- **Explicit Two-Sided Commitment:** Farmer approval reserves inventory and creates `PENDING_CONFIRMATION` orders; buyers must still confirm before `CONFIRMED`.
- **Committed Inventory Lock:** Once inventory is reserved/collected, farmers cannot silently reduce quantity or cancel committed orders (only uncommitted `available_quantity_grams` can be cancelled).
- **Direct Farmer–Buyer Payments:** Cash or UPI payments are settled directly between farmer and buyer; PolamRaksha records self-reported payment references and acknowledgements and **never claims independent bank/UPI verification**.

---

## 15. Recovery and Reallocation System

Implemented in [`backend/app/modules/orders/recovery.py`](backend/app/modules/orders/recovery.py):

```mermaid
flowchart LR
    O["Order (PENDING_CONFIRMATION / CONFIRMED)"] -->|"Buyer Cancels / Timeout"| REL["Release Uncollected Grams Atomically"]
    REL --> CHK{"Spoilage Deadline Feasible?"}
    CHK -->|No| EXP["Mark Unrecoverable / Expired"]
    CHK -->|Yes| SB["Check Standby / Remaining Eligible Bids"]
    SB -->|Explicit Consent + Valid| NEW["Create Recovery Order (recovered_from_order_id)"]
    SB -->|No Eligible Buyers| AVAIL["Inventory Remains Available in Listing"]
```

- Unaffected confirmed orders remain completely untouched.
- Cancellation updates buyer reliability score (`buyer_reliability_events`).
- Recovery respects remaining collection deadlines and requires explicit standby buyer consent.

---

## 16. System Architecture

```mermaid
flowchart TB
    Users["Farmers / Buyers / Operators / Admins"] -->|"HTTPS / WSS"| FE["React 18 + Vite PWA (Port 5173 / CDN)"]
    FE -->|"REST /api/v1/* + WS /ws/*"| BE["FastAPI Modular Monolith (Port 8000)"]
    Phone["Keypad Phone Farmer"] -->|"Voice + DTMF"| Exotel["Exotel Cloud Telephony"]
    Exotel -->|"HTTPS via Static ngrok Domain"| GW["Restricted Exotel Gateway (Port 8001)"]

    BE --> DB[("MongoDB 7 Replica Set")]
    GW --> DB
    Worker["Background Worker (app.workers.runner)"] --> DB
    BE --> Solver["OR-Tools CP-SAT Solver"]
    Worker --> Solver
    BE --> Media["Local uploads/ or Cloudflare R2"]
    GW --> Audio["Static 8kHz Telugu WAVs (frontend/public/audio/te/)"]
```

- **Restricted Gateway Isolation:** `app.exotel_gateway` exposes **only** `/health`, `/api/v1/ivr/exotel/*`, and `/api/v1/ivr/audio/*` — the main application API, admin routes, and farmer PII routes are never exposed through the public ngrok tunnel.

---

## 17. Technology Stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Frontend** | React 18, TypeScript 5.7, Vite 6 | Strict type-safe SPA & PWA build |
| **Styling & UI** | Tailwind CSS v4, shadcn/ui, Lucide Icons | Accessible, high-contrast mobile-first UI |
| **State & Forms** | TanStack Query v5, React Hook Form, Zod | Server-state caching & validated forms |
| **i18n, Maps, Charts** | i18next (`te`/`en`/`hi`/`ta`), Leaflet, Recharts | Multilingual UI, produce maps, analytics |
| **PWA** | `vite-plugin-pwa` (Workbox) | Installable manifest & safe static/public caching |
| **Backend** | FastAPI, Python 3.12, Pydantic v2 | Modular monolith REST & WebSocket API |
| **Database** | MongoDB 7 Replica Set (`pymongo.AsyncMongoClient`) | Primary database, ACID transactions, JSON Schema |
| **Optimization** | Google OR-Tools CP-SAT | Constrained multi-buyer allocation |
| **Security** | PyJWT (HS256), Argon2id (`argon2-cffi`) | Short-lived access JWT, HttpOnly refresh cookies, PIN hashing |
| **Telephony** | Exotel + ngrok Static Dev Domain (`cloudflared` optional) | Keypad-phone Telugu IVR webhooks |
| **Testing & QA** | Pytest, Vitest, Playwright, Ruff, Mypy, `tsc` | Automated verification & static analysis |
| **Optional Integrations** | OSRM, `data.gov.in`, Cloudflare R2, Web Push VAPID, `edge-tts` + `av` | All have local fallbacks or are optional/disabled by default |

---

## 18. Database Architecture

MongoDB is the **sole primary database**, initialized with `$jsonSchema` validators and unique/compound indexes in [`backend/app/db/migrations.py`](backend/app/db/migrations.py).

- **Collections (`backend/app/db/collections.py`):** `users`, `farmer_profiles`, `buyer_profiles`, `assisted_access_relationships`, `phone_otp_challenges`, `refresh_tokens`, `crop_catalog`, `produce_listings`, `auctions`, `bid_revisions`, `allocation_runs`, `allocations`, `orders`, `collection_records`, `dispute_cases`, `buyer_reliability_events`, `ivr_sessions`, `road_distance_cache`, `transport_quotes`, `market_reference_prices`, `notifications`, `scheduled_jobs`, `transactional_outbox_events`, `audit_events`, `idempotency_records`, `schema_migrations`.

```mermaid
erDiagram
    USERS ||--o| FARMER_PROFILES : has
    USERS ||--o| BUYER_PROFILES : has
    USERS ||--o{ ASSISTED_ACCESS_RELATIONSHIPS : authorizes
    CROP_CATALOG ||--o{ PRODUCE_LISTINGS : categorizes
    USERS ||--o{ PRODUCE_LISTINGS : owns
    PRODUCE_LISTINGS ||--|| AUCTIONS : opens
    AUCTIONS ||--o{ BID_REVISIONS : receives
    AUCTIONS ||--o{ ALLOCATION_RUNS : solves
    ALLOCATION_RUNS ||--o{ ALLOCATIONS : contains
    ALLOCATIONS ||--o| ORDERS : creates
    ORDERS ||--o{ COLLECTION_RECORDS : tracks
    ORDERS ||--o{ DISPUTE_CASES : raises
    USERS ||--o{ IVR_SESSIONS : authenticates
```

---

## 19. Backend Architecture and API Documentation

All REST endpoints are prefixed with `/api/v1` (interactive Swagger docs at `http://127.0.0.1:8000/docs`).

| Domain | Key Endpoints | Authorization |
| --- | --- | --- |
| **System** | `GET /health`, `GET /ready` | Public |
| **Auth** | `POST /auth/otp/request`, `POST /auth/register`, `POST /auth/login`, `POST /auth/pin-login`, `POST /auth/pin-reset`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/deactivate` | Public / Bearer JWT |
| **Farmers** | `POST /farmers/assisted`, `GET /farmers/assisted`, `GET /farmers/{farmer_id}/profile` | `OPERATOR` / Owner |
| **Crops & Listings** | `GET /crops`, `GET /listings`, `GET /listings/mine`, `POST /listings/schedule-preview`, `POST /listings`, `PATCH /listings/{id}`, `POST /listings/{id}/cancel-uncommitted`, `GET /listings/{id}/receipt`, `POST/GET/DELETE /listings/photos` | Public (sanitized) / `FARMER` / `OPERATOR` |
| **Auctions & WS** | `GET /auctions`, `GET /auctions/{id}`, `POST /auctions/{id}/bids`, `WS /ws/auctions/{id}?token=...` | Public / `BUYER` / Auth WS |
| **Allocations** | `POST /allocations/auctions/{id}/run`, `POST /allocations/{run_id}/approve`, `GET /allocations/auctions/{id}`, `GET /allocations/runs` | Owner / `OPERATOR` / `ADMIN` |
| **Orders** | `GET /orders/mine`, `GET /orders/reliability/me`, `GET /orders/{id}`, `POST /orders/{id}/confirm`, `POST /orders/{id}/cancel`, `POST /orders/{id}/collect`, `POST /orders/{id}/payment-ack`, `POST /orders/{id}/dispute` | Order Farmer / Buyer / `OPERATOR` / `ADMIN` |
| **Logistics & Prices** | `POST /logistics/quote`, `GET /logistics/map-points`, `GET /market-prices`, `POST /market-prices/import` | Auth / Public (sanitized) / `ADMIN` |
| **IVR & Exotel** | `GET /ivr/prompts`, `POST /ivr/sessions`, `POST /ivr/sessions/{id}/dtmf`, `GET/POST /ivr/exotel/passthru`, `GET/POST /ivr/exotel/switchcase`, `GET /ivr/exotel/gather`, `GET/HEAD /ivr/exotel/audio-prompt`, `GET/HEAD /ivr/audio/{lang}/{filename}` | Webhook Token / Signature |
| **Notifications & Admin** | `GET /notifications`, `POST /notifications/{id}/read`, `WS /ws/notifications`, `GET /analytics/impact`, `GET /admin/*`, `POST /demo/scenario/*` | Auth / `ADMIN` |

---

## 20. Complete Exotel IVR Documentation

- **Simplified Hackathon Menu (`IVR_ADVANCED_FEATURES_ENABLED=false`, `IVR_DYNAMIC_AUDIO_ENABLED=false`):**
  - **PIN Auth:** Static Gather (`auth_pin.wav`) → Synchronous Passthru (`GET /api/v1/ivr/exotel/passthru`) → Argon2id PIN verification → `{"select": "MAIN_MENU"}`.
  - **Press `1` (Sell Produce):** `SELL_SELECT_CROP` (`1` Tomato, `2` Onion, `3` Brinjal) → `SELL_ENTER_QUANTITY` → `SELL_ENTER_PRICE` → `SELL_SELECT_URGENCY` (`1`–`4`) → `SELL_CONFIRM` → `SELL_CREATED` (persists real listing & auction in MongoDB).
  - **Press `2` (Check Produce Status):** Queries live MongoDB listings, auctions, allocation runs, and orders and routes Switch Case to `APPROVAL_PENDING`, `PARTIALLY_ALLOCATED`, `PRODUCE_ALLOCATED`, `PRODUCE_ACTIVE`, `PRODUCE_COMPLETED`, or `NO_ACTIVE_LISTING`.
  - **Press `0` (Help):** Routes to `HELP` (`help.wav`).
- **Audio Format:** All Exotel WAV files in `frontend/public/audio/te/` are strictly **8000 Hz, mono (1 channel), 16-bit PCM WAV**.
- **Advanced IVR (Preserved):** Options `3`/`4`/`5`, multi-listing selection, `audio_composer.py` (HMAC-signed dynamic WAVs), and `scripts/generate_telugu_audio.py` remain intact behind feature flags. See [docs/EXOTEL_HACKATHON_FLOW.md](docs/EXOTEL_HACKATHON_FLOW.md).

---

## 21. Security, Privacy and Reliability

- **Authentication & Hashing:** Short-lived JWT access tokens + HttpOnly `polam_refresh_token` + `polam_csrf_token` cookies; Argon2id hashing (`argon2-cffi`) for passwords, PINs, and OTPs; PIN lockout (`pin_max_failed_attempts=5`, `pin_lockout_minutes=15`).
- **Farmer PII Isolation:** Public listing and map endpoints expose only `approx_location_label` and jittered coordinates; `exact_pickup_address` and phone numbers are restricted to the owner farmer, explicitly assigned operator, or confirmed order buyer.
- **Webhook & Gateway Security:** Exotel endpoints verify webhook token/HMAC and `AccountSid`, mask phone numbers (`******1234`) and redact `Digits`/`token` in logs, enforce idempotency (`last_webhook_id`), and run on an isolated ASGI app (`app.exotel_gateway`).
- **Photo Sanitization:** Uploaded JPEG/PNG/WebP images are validated by magic bytes and stripped of EXIF GPS metadata before storage.

---

## 22. Multilingual Support and Accessibility

- **Languages:** English (`en`), Telugu (`te`), Hindi (`hi`), and Tamil (`ta`) via `i18next`, with localized crop names (`name_en`, `name_te`, `name_hi`, `name_ta`) in `crop_catalog`.
- **PWA & Offline Scope:** Installable manifest + Workbox service worker (`frontend/vite.config.ts`) caches static app shell assets and public `/api/v1/crops` & `/api/v1/market-prices` (`StaleWhileRevalidate`). Auth, bidding, orders, and listing mutations are strictly `NetworkOnly` and require live backend connectivity.

---

## 23. Project Directory Structure

```text
polam-raksha/
├── backend/
│   ├── app/
│   │   ├── core/            # Config, Argon2/JWT security, logging, errors
│   │   ├── db/              # PyMongo Async client, document helpers, migrations
│   │   ├── modules/         # auth, farmers, listings, auctions, allocation, orders,
│   │   │                    # logistics, market_prices, ivr, notifications, admin, demo
│   │   ├── workers/         # Background job & outbox runner (app.workers.runner)
│   │   ├── main.py          # Main FastAPI app (port 8000)
│   │   └── exotel_gateway.py# Restricted Exotel-only ASGI gateway (port 8001)
│   ├── scripts/             # seed_demo.py, generate_telugu_audio.py, export_openapi.py
│   ├── tests/               # Pytest unit & integration suites
│   └── pyproject.toml
├── frontend/
│   ├── public/              # PWA icons & 8kHz Telugu WAV audio assets (audio/te/)
│   ├── src/
│   │   ├── app/             # Router & root layout
│   │   ├── components/      # Shared & shadcn/ui components
│   │   ├── features/        # farmer, buyer, operator, admin, auctions, orders, ivr
│   │   ├── hooks/           # TanStack Query hooks & WebSocket client
│   │   ├── locales/         # en, te, hi, ta translations
│   │   └── services/        # Typed API client
│   └── tests/               # Vitest unit tests & Playwright E2E specs
├── docs/                    # Architecture, API, Exotel, deployment & test docs
├── docker-compose.yml       # Local MongoDB 7 replica set + backend + frontend
├── .env.example             # Secret-free environment template
└── README.md
```

---

## 24. Prerequisites and First-Time Setup

- **Tools:** Git, Python `3.12`, Node.js `20+` & `npm`, Docker Desktop (for local MongoDB replica set) or MongoDB Atlas URI, `ngrok` (for permanent Exotel webhook domain; `cloudflared` optional).
- **One-Time ngrok Setup:** Install ngrok (`winget install Ngrok.Ngrok`), authenticate once with `ngrok config add-authtoken <YOUR_NGROK_TOKEN>` (stored in user profile, never inside the repository), and assign your static free dev domain (e.g. `https://tablet-sharply-justness.ngrok-free.dev`).
- **Optional:** Exotel account (for live phone calls); `edge-tts` + `av` (`uv pip install edge-tts av`) only if regenerating Telugu WAVs.

```powershell
# 1. Clone & configure environment
git clone <your-repo-url> polam-raksha
cd polam-raksha
copy .env.example .env

# 2. Backend setup (using uv or python -m venv)
cd backend
uv venv --python 3.12 .venv
uv sync --python 3.12
.\.venv\Scripts\python.exe -m app.db.migrations
.\.venv\Scripts\python.exe scripts\seed_demo.py --confirm-demo

# 3. Frontend setup
cd ..\frontend
npm install
```

*(On macOS/Linux, replace `.\.venv\Scripts\python.exe` with `./.venv/bin/python`.)*

---

## 25. Complete Five-Terminal Quick Start

### One-Command Startup Automation (Windows PowerShell)

```powershell
# Start MongoDB, Backend (8000), Worker, Exotel Gateway (8001), ngrok (--inspect=false), and Frontend (5173)
.\scripts\start-dev.ps1

# Safely stop only the windows launched by start-dev.ps1 (preserves MongoDB data)
.\scripts\stop-dev.ps1
```

### Manual Five-Terminal Startup

*(Developers using a different clone path or their own assigned ngrok domain can substitute their directory and `IVR_PUBLIC_BASE_URL`.)*

### Terminal 1 — MongoDB and FastAPI Backend
```powershell
cd W:\Projects\polam-raksha
docker compose up -d mongo
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
*Runs MongoDB replica set (`27018`) and the main REST + WebSocket API (`8000`).*

### Terminal 2 — Background Worker
```powershell
cd W:\Projects\polam-raksha\backend
.\.venv\Scripts\python.exe -m app.workers.runner
```
*Closes expired auctions, executes OR-Tools CP-SAT allocations, processes confirmation timeouts, and dispatches outbox notifications.*

### Terminal 3 — Restricted Exotel Gateway
```powershell
cd W:\Projects\polam-raksha\backend
.\.venv\Scripts\python.exe -m uvicorn app.exotel_gateway:app --host 127.0.0.1 --port 8001 --no-access-log
```
*Exposes only Exotel webhooks and 8 kHz Telugu WAV audio (`8001`).*

### Terminal 4 — ngrok Static Public Tunnel
```powershell
ngrok http 127.0.0.1:8001 --url https://tablet-sharply-justness.ngrok-free.dev --inspect=false
```
*Exposes only port `8001` on your permanent ngrok HTTPS domain (`--inspect=false` prevents capturing farmer PINs and webhook secrets). Optional alternative: `cloudflared tunnel --url http://127.0.0.1:8001`.*

### Terminal 5 — React Frontend
```powershell
cd W:\Projects\polam-raksha\frontend
npm run dev -- --port 5173
```
*Serves the Smartphone PWA and Desktop web app (`5173`).*

---

## 26. Service URLs and Ports

| Service | Address |
| --- | --- |
| Frontend PWA | `http://localhost:5173` |
| Backend API | `http://127.0.0.1:8000` |
| Swagger / OpenAPI | `http://127.0.0.1:8000/docs` |
| Restricted Exotel Gateway | `http://127.0.0.1:8001` |
| MongoDB | `localhost:27018` |
| Public Tunnel (ngrok) | `https://tablet-sharply-justness.ngrok-free.dev` |

> Your assigned ngrok development domain remains consistent across restarts while the account and domain assignment remain unchanged, so Exotel Passthru URLs only need updating once (or if `IVR_WEBHOOK_SECRET` is rotated). Never expose port `8000` through the telephony tunnel, and keep the local computer and required services running during live IVR calls.

---

## 27. Environment Variables

Full template in [`.env.example`](.env.example). Key variables from [`backend/app/core/config.py`](backend/app/core/config.py):

```env
APP_ENV=development
MONGODB_URI=mongodb://localhost:27018/polamraksha?directConnection=true
MONGODB_DB=polamraksha
JWT_SECRET_KEY=<32+-char-random-secret>
IVR_WEBHOOK_SECRET=<24+-char-random-secret>
COOKIE_SECURE=false
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]

# Simplified Hackathon IVR & Static ngrok Tunnel
IVR_ADVANCED_FEATURES_ENABLED=false
IVR_DYNAMIC_AUDIO_ENABLED=false
IVR_TUNNEL_PROVIDER=ngrok
IVR_PUBLIC_BASE_URL=https://tablet-sharply-justness.ngrok-free.dev

# Local OTP (for isolated local testing only; set exotel_sms after DLT approval)
OTP_PROVIDER=local_dev
EXOTEL_ACCOUNT_SID=<your-account-sid>
EXOTEL_APP_ID=1410291
EXOTEL_EXOPHONE=04045900062
VITE_IVR_PHONE_NUMBER=04045900062
EXOTEL_API_KEY=<your-api-key>
EXOTEL_API_TOKEN=<your-api-token>
```

> `APP_ENV=production` enforces strong secrets, `COOKIE_SECURE=true`, and rejects `localhost`/wildcard `CORS_ORIGINS`.

---

## 28. Testing and Quality Assurance

| Suite / Tool | Command | Latest Observed Result |
| --- | --- | --- |
| **Backend Lint** | `cd backend && .\.venv\Scripts\ruff.exe check app` | **Passed** (0 errors) |
| **Backend Types** | `cd backend && .\.venv\Scripts\mypy.exe app` | **Passed** (0 issues across 96 files) |
| **Backend Suite** | `cd backend && .\.venv\Scripts\pytest.exe -v` | **62 passed** (62/62) |
| **Frontend Types** | `cd frontend && npm run typecheck` | **Passed** (`tsc --noEmit`) |
| **Frontend Unit Tests** | `cd frontend && npm test` | **11 passed** (3 files) |
| **Frontend & PWA Build** | `cd frontend && npm run build` | **Passed** (`dist/sw.js`, 104 precache entries) |
| **Playwright E2E** | `cd frontend && npx playwright test` | Spec present (`polamraksha.spec.ts`); requires live servers, not run in final sandboxed pass |
| **Live Exotel Phone Calls** | Real call to Exotel App `1410291` (`04045900062`) | PIN auth & Option 1 Sell Produce live-verified previously; post-optimization latency & Option 2 Switch Case branches pending fresh live call |

---

## 29. Demonstration Guide for Hackathon Judges

1. **Setup:** Start the 5 terminals (Section 25) and run `scripts/seed_demo.py --confirm-demo` (or create fresh accounts via `/register`).
2. **Keypad Phone Demo:** Call the PolamRaksha IVR number (`04045900062`) → enter Farmer PIN `#` → press `1` → select Crop (`1` Tomato) → enter quantity & reserve price → confirm → show the newly created listing immediately on the Farmer & Buyer dashboards.
3. **Buyer Bidding & OR-Tools Allocation:** Log in as Buyer → filter produce → place bid with collection ETA & transport responsibility → close auction / run allocation → show Farmer Approval → Buyer Confirmation → Order Collection & Payment Reporting.
4. **Assisted Operator & Multilingual PWA:** Switch UI between Telugu, English, Hindi, and Tamil; demonstrate mobile responsive view and Operator consent-based onboarding.

---

## 30. Screenshots and Product Preview

No static screenshots are currently committed in the repository. Screenshots to capture before final submission:
- [ ] Landing page & language switcher (`te` / `en` / `hi` / `ta`)
- [ ] Farmer Dashboard (listings, live auction, allocation proposal approval)
- [ ] Buyer Marketplace & Bidding view (with Leaflet map)
- [ ] Order & Collection Management panel
- [ ] Operator Assisted Onboarding & Printable Receipt
- [ ] Admin Dashboard & Impact Analytics
- [ ] Mobile PWA view (`360px`) & Exotel flow diagram

---

## 31. Deployment Architecture

- **Hackathon Demo:** Local Docker MongoDB (or MongoDB Atlas M0 free tier) + local FastAPI/Worker/Gateway + static `ngrok` domain (`--inspect=false`, or optional `cloudflared`) + Vite dev/preview. Note that ngrok Free requires the local machine to remain running and does not provide guaranteed production uptime.
- **Free-Tier Cloud Options:** Frontend on Cloudflare Pages / Vercel / Netlify; MongoDB on Atlas M0 (512 MB limit); photos on Cloudflare R2 (10 GB free tier).
- **Important Caveat:** Always-on production availability (24/7 FastAPI + background worker + persistent WebSockets + paid Exotel virtual number + TRAI DLT SMS) requires paid hosting/telephony and is not guaranteed by free-tier plans. See [docs/FREE_TIER_DEPLOYMENT_GUIDE.md](docs/FREE_TIER_DEPLOYMENT_GUIDE.md).

---

## 32. Current Implementation Status

- **Complete & Automated-Tested:** Auth/RBAC, Farmer/Buyer/Operator/Admin dashboards, Produce Listings, Real-time WebSocket Auctions, OR-Tools CP-SAT Allocation, Strict Farm-Gate Pricing, Orders & Cancellation Recovery, Direct Payment Reporting, Notifications, 4-Language i18n, PWA Build, Restricted Exotel Gateway, Simplified Hackathon IVR (Option 1 + DB-driven Option 2 + Option 0).
- **Pending External / Live Steps:** TRAI DLT SMS approval (`OTP_PROVIDER=local_dev`), live Exotel call verification of newly updated Option 2 Switch Case branches & post-optimization latency, Playwright full-stack browser run, and production cloud deployment.

---

## 33. Challenges Faced and Solutions

- **Exotel Authentication Timeout (3.8s–6.4s on Atlas):** Caused by 9–10 sequential MongoDB Atlas round-trips per webhook. Reduced to 3–4 round-trips by removing redundant pre-queries, deferring session persistence, using single `upsert=True` saves, keeping `minPoolSize=2`, and adding compound `ivr_sessions` index — bringing Atlas `exotel_passthru` latency down to `286–350 ms`.
- **Exotel Dynamic Greeting `Content-Type`:** Starlette appended `; charset=utf-8` to `text/plain`; fixed with explicit `Content-Type: text/plain` headers on `GET` and `HEAD`.
- **WAV Sample Rate Mismatch:** TTS outputs at `48000 Hz` failed Exotel playback; standardized all clips to `8000 Hz, mono, 16-bit PCM WAV`.
- **Phone Normalization & DTMF Quotes:** Normalized `0...`, `91...`, `+91...` caller IDs to `+91XXXXXXXXXX` and stripped Exotel's surrounding quotes and `#` suffix.
- **Crop Name Resolution (`Crop #xxxxxx`):** Fixed catalog lookup and serialization across IVR and web dashboards so canonical bilingual crop names always resolve.

---

## 34. Social, Economic and Environmental Impact

- **Economic:** Intended to help farmers recover value from surplus/perishable crops while protecting minimum farm-gate prices.
- **Social:** Designed for digital inclusion across smartphone, keypad-phone, and assisted-access farmers in regional languages.
- **Environmental:** Aims to reduce avoidable post-harvest food waste and wasted agricultural inputs.
- **Intended SDG Alignment:** SDG 1 (No Poverty), SDG 2 (Zero Hunger), SDG 8 (Decent Work & Economic Growth), SDG 10 (Reduced Inequalities), SDG 12 (Responsible Consumption & Production). *(Intended contributions, not measured production claims.)*

---

## 35. Scalability and Sustainability

Scaling from hackathon MVP to production is documented in [docs/FUTURE_SCALING_ROADMAP.md](docs/FUTURE_SCALING_ROADMAP.md): Atlas M10+ clusters, Redis pub/sub only when scaling horizontally beyond a single WebSocket instance, dedicated worker replicas, Cloudflare R2 media storage, paid Exotel virtual numbers, and TRAI DLT SMS.

---

## 36. Future Roadmap

- **Post-Hackathon:** Enable `IVR_ADVANCED_FEATURES_ENABLED=true` and `IVR_DYNAMIC_AUDIO_ENABLED=true` (personalized Telugu WAV announcements, phone-based offer approval, price update, and cancellation), complete TRAI DLT SMS, and run full Playwright E2E in CI.
- **Long-Term:** FPO & village service center integrations, regional crop/language expansion, quality grading workflows, and market intelligence.

---

## 37. Troubleshooting Guide

- **MongoDB connection errors:** Ensure Docker Desktop is running and `docker compose up -d mongo` initialized replica set `rs0` (`localhost:27018`), or verify `MONGODB_URI` & IP whitelist in Atlas.
- **Exotel calls hang up / fail PIN:** Ensure Terminal 3 (`app.exotel_gateway`, port `8001`) and Terminal 4 (`ngrok http 127.0.0.1:8001 --url https://tablet-sharply-justness.ngrok-free.dev --inspect=false`) are running, verify `https://tablet-sharply-justness.ngrok-free.dev/health` returns `200 OK`, and ensure `IVR_WEBHOOK_SECRET` matches `?token=...` in Exotel.
- **Audio won't play in Exotel:** Verify every `.wav` in `frontend/public/audio/te/` is `8000 Hz, 1 channel, 16-bit PCM` (`python scripts/generate_telugu_audio.py --check`).
- **Missing crops in IVR/Web:** Run `.venv\Scripts\python.exe -m app.db.migrations` to seed default `TOMATO`, `ONION`, and `BRINJAL` records.

---

## 38. Documentation Index

- [Message Central SMS OTP Setup & Hybrid Fallback](docs/MESSAGE_CENTRAL_OTP_SETUP.md)
- [Exotel Hackathon IVR Flow](docs/EXOTEL_HACKATHON_FLOW.md) & [Exotel Complete Flow](docs/EXOTEL_COMPLETE_FLOW.md)
- [Hackathon Feature Status](docs/HACKATHON_FEATURE_STATUS.md) & [End-to-End Test Report](docs/END_TO_END_TEST_REPORT.md)
- [Free-Tier Deployment Guide](docs/FREE_TIER_DEPLOYMENT_GUIDE.md) & [Future Scaling Roadmap](docs/FUTURE_SCALING_ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md), [Decisions (ADRs)](docs/DECISIONS.md) & [API Specification](docs/API.md)
- [Allocation Engine](docs/ALLOCATION.md), [Security](docs/SECURITY.md) & [PWA Behavior](docs/PWA.md)
- [Demo Script](docs/DEMO.md), [External Services](docs/EXTERNAL_SERVICES.md) & [Known Limitations](docs/KNOWN_LIMITATIONS.md)

---

## 39. Team and Contributions

- **Team:** 404 Creeper — **SolveX Hackathon**
- **Institution:** The Apollo University
- **Members:** Emparala Bhavdeep Sai, Kalluri Vaishnavi

---

## 40. Contributing, License and Acknowledgements

- **Contributing:** Follow `AGENTS.md` engineering principles (strict Python/TypeScript typing, integer paise & grams, UTC internally / IST display, no duplicate business logic). Run `ruff check app`, `mypy app`, `pytest -v`, `npm run typecheck`, `npm test`, and `npm run build` before submitting PRs.
- **License:** No `LICENSE` file is currently present in the repository root.
- **Acknowledgements:** Built with FastAPI, React, Vite, Tailwind CSS, shadcn/ui, MongoDB, Google OR-Tools, Exotel, ngrok, Leaflet/OpenStreetMap, and Recharts.

---

## 41. Conclusion and Project Vision

**Every harvest deserves a market. Every farmer deserves access.**
