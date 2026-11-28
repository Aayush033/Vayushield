# VayuShield AI — System Architecture & Engineering Blueprint

## 1. System Overview

VayuShield AI is an environmental intelligence platform designed to address severe winter smog across Indian metropolitan regions. The system bridges the gap between real ambient air-quality sensor data, household lifestyles, and community-level collective action.

```
+-----------------------------------------------------------------------------------+
|                            VAYUSHIELD AI STUDIO (SPA)                             |
|  [Tab 1: Air Pulse]  [Tab 2: Home Shield]  [Tab 3: Impact Lab]  [Tab 4: Community]|
|                 +-------------------------------------------------+               |
|                 |    Persistent Contextual AI Assistant Drawer    |               |
|                 +-------------------------------------------------+               |
+-----------------------------------------------------------------------------------+
                                        | (HTTP / REST API)
                                        v
+-----------------------------------------------------------------------------------+
|                              FASTAPI APPLICATION LAYER                            |
|  - Middleware: Security Headers, Latency Tracking, In-Memory Rate Limiting        |
|  - Routers: Air Quality, Household, Impact Lab, Community, Assistant             |
+-----------------------------------------------------------------------------------+
       |                        |                         |                  |
       v                        v                         v                  v
+--------------+       +------------------+      +---------------+   +--------------+
| AIR QUALITY  |       | HOUSEHOLD ENGINE |      | IMPACT ENGINE |   |  COMMUNITY   |
|  MANAGEMENT  |       | - CADR Sizing    |      | - Deterministic|  | - Group Mgt  |
| - CPCB / OGD |       | - Solar Convect. |      |   Calculators |   | - Action Mgt |
| - OpenAQ v3  |       |   Timeline       |      | - Reusable    |   | - Verified   |
| - Open-Meteo |       | - Indoor Hacks   |      |   Registries  |   |   Ledger     |
+--------------+       +------------------+      +---------------+   +--------------+
       |                                                  |                  |
       |                                                  v                  v
       |                                        +-----------------------------------+
       |                                        |         PERSISTENCE LAYER         |
       |                                        | SQLAlchemy 2.0 (SQLite / Postgres)|
       |                                        +-----------------------------------+
       |
       +--------------------------------------------+
                                                    |
                                                    v
+-----------------------------------------------------------------------------------+
|                       GENAI MULTI-MODEL FALLBACK ORCHESTRATION                    |
|  Primary: gemini-3.8-flash  --> Fallback 1: gemini-3.6-flash  --> Fallback 2:     |
|                                                               gemini-3.5-flash-lite|
|  - Transient error detection (Timeouts, 503, 500)                                 |
|  - Permanent guard (No fallback on 401/403, 400, safety blocks)                   |
|  - Precise telemetry: model_used, latency_ms, total_latency_ms, fallback_used     |
+-----------------------------------------------------------------------------------+
```

---

## 2. Layer Responsibilities

### Presentation Layer (`/static`)
- Pure, semantic HTML5, CSS3, and modern vanilla JavaScript with no bulky framework overhead.
- High-contrast, responsive interface themed around the **VayuShield Air Intelligence Studio** visual identity.
- Shared application state preserving selected Indian city, language (English, Hindi, Punjabi), and active session.

### Application & API Layer (`/app/api`, `/app/main.py`)
- High-throughput asynchronous routing powered by FastAPI.
- Rate limiting using sliding window timestamps.
- Security headers enforcing `nosniff`, `DENY` clickjacking, and strict referrer policy.

### Service Layer (`/app/services`)
- **`air_quality/`**: Adapter pattern isolating external telemetry APIs. Features tiered lookup: official CPCB -> OpenAQ sensor -> Open-Meteo atmospheric model. Official CPCB breakpoint calculations and sub-index interpolation.
- **`impact/`**: Fully deterministic mathematical calculation pipeline. Contains data-driven registries: `EMISSION_FACTORS` and `HABIT_SWAP_REGISTRY`.
- **`household/`**: ANSI/AHAM AC-1 room volume and CADR calculation, diurnal solar convection and thermal inversion timeline.
- **`community/`**: Manages community action groups (RWAs, housing societies, schools) and audited community ledgers.
- **`ai/`**: Google GenAI Python SDK (`google-genai==2.34.0`) orchestration service with sequential fallback, high-precision timing, and structured prompt engineering.

### Database & Persistence Layer (`/app/db`)
- SQLAlchemy 2.0 ORM with repository pattern.
- Thread-safe local SQLite for development; zero code changes needed to bind Cloud SQL PostgreSQL for production Cloud Run deployments.

---

## 3. Data Integrity & Safety Guarantees

1. **Deterministic Separation**: Environmental savings ($\text{CO}_2\text{e}$ avoided, $\text{PM}_{2.5}$ avoided, INR saved) and CADR sizing are computed purely in deterministic Python logic. Generative AI is used to provide qualitative explanations and action plans, but never calculates or overrides numerical outputs.
2. **Honest AI Service State**: When external AI providers or API keys are unavailable, VayuShield AI reports an honest service error with diagnostic status. It never returns fake or pre-canned AI responses.
3. **Sensor Attribution**: Forecast model grids (Open-Meteo) are explicitly labelled `MODEL_FORECAST` and never disguised as ground sensor observations.

