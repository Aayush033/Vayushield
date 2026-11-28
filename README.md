# VayuShield AI

> **Understand Your Air. Protect Your Home. Change Your Neighbourhood.**

A production-quality, Generative AI-powered winter smog and air-pollution intelligence platform engineered for families, housing societies, and communities across India.

---

## 1. Project Overview

During northern Indian winters, severe atmospheric temperature inversions trap vehicular exhaust, biomass combustion, dust, and agricultural smoke within a shallow planetary boundary layer. Ambient Air Quality Index (AQI) values frequently surge into the **Very Poor (301-400)** and **Severe (401-500+)** categories, impacting millions of households.

Most public air-quality apps merely say:
> *"The air is bad. Wear a mask and stay indoors."*

**VayuShield AI** is engineered as a true intelligence system connecting:
$$\text{Real Air Quality Data} \longrightarrow \text{Household Lifestyle Profile} \longrightarrow \text{Deterministic Impact Engine} \longrightarrow \text{Genuine GenAI Personalization} \longrightarrow \text{Community Clean-Air Network}$$

It shows users:
1. **What is happening in the air right now** (with verified ground sensors and atmospheric model forecasts).
2. **What they can change** in their daily commute, cooking, heating, and waste habits.
3. **What measurable environmental and financial savings** are realistically achieved.
4. **How communities (RWAs, housing societies, schools)** can collaborate on verified anti-smog initiatives.

---

## 2. Challenge 6 Problem Statement Alignment

| Challenge Requirement | VayuShield AI Implementation |
|---|---|
| **Low-emission daily routines** | **Home Shield Tab**: Personalized 24-Hour AirShield routines adapted to family size, vulnerabilities (children, elderly, asthma), and live AQI. |
| **Indoor air quality hacks** | **Home Shield Tab**: ANSI/AHAM AC-1 CADR room volume calculator ($V \times 4.5\text{ ACH}$); source-attributed indoor hacks (wet mopping, kitchen venting). |
| **Sustainable alternatives** | **Impact Lab Tab**: 8 deterministic lifestyle swaps across Transport, Cooking & Heating, Waste, and Household. |
| **Tailored to location & lifestyle** | Configurable Indian cities (Delhi, Gurugram, Noida, Ghaziabad, Ludhiana, Amritsar, Chandigarh, Kanpur, Lucknow, Patna, Mumbai, Pune, Bengaluru, Hyderabad, Kolkata, Chennai, Jaipur). Multi-lingual support in English, Hindi (हिन्दी), and Punjabi (ਪੰਜਾਬੀ). |
| **Direct impact explanation** | **Deterministic Impact Engine**: Reusable registry calculating $\text{CO}_2\text{e}$ avoided (kg), $\text{PM}_{2.5}$ avoided at source (g), and expense saved (₹) with Gemini contextual explanations. |
| **Community-level action** | **Community Action Tab**: RWA group coordination, verified impact ledger, and AI-generated Clean-Air Action Briefs. |
| **Genuine GenAI integration** | Server-side multi-model Gemini orchestration (`gemini-3.8-flash` $\to$ `gemini-3.6-flash` $\to$ `gemini-3.5-flash-lite`) with exact attribution and latency telemetry. |

---

## 3. Four Distinctive and Fully Functional UI Tabs

VayuShield AI provides exactly four primary analytical workspaces with a unified **VayuShield Air Intelligence Studio** visual design system:

```
[ 1. AIR PULSE ]   [ 2. HOME SHIELD ]   [ 3. IMPACT LAB ]   [ 4. COMMUNITY ACTION ]
```

1. **AIR PULSE — Real-World Air Intelligence**:
   - Current Indian National AQI (0-500 scale) with official CPCB categories (**Good**, **Satisfactory**, **Moderate**, **Poor**, **Very Poor**, **Severe**).
   - All 8 designated Indian NAQI pollutants supported ($\text{PM}_{2.5}$, $\text{PM}_{10}$, $\text{NO}_2$, $\text{SO}_2$, $\text{CO}$, $\text{O}_3$, $\text{NH}_3$, and $\text{Pb}$) with units, CPCB sub-index, and category tags.
   - 24-hour hourly atmospheric forecast and diurnal thermal inversion cycle.
   - Transparent data provenance badges: `OFFICIAL CPCB NAQI` (verified 24h regulatory average with $\ge 16\text{h}$ completeness and $\ge 3$ pollutants), `MONITORING STATION AIR QUALITY INDICATOR` (indicative OpenAQ ground telemetry; never mislabelled as official CPCB NAQI or verified ground sensor), `MODEL-DERIVED POLLUTION INDICATOR` (atmospheric chemical transport forecast), or `CACHED`.

2. **HOME SHIELD — Personalized Household Air Protection**:
   - Interactive Household Air Profile (commute km/mode, cooking fuel, vulnerable family members: children, elderly, asthma).
   - Strict privacy consent model: When consent is not granted (`consent_given=False`), optional sensitive household demographics are not persisted in the database and never transmitted to external AI providers.
   - **Indoor AQ Lab CADR Sizing**: Sizing formula based on room length, width, and height ($V \times 4.5\text{ ACH}$) comparing user purifier CADR to evaluate achieved ACH and time to clear 80% room smoke.
   - **Adaptive Ventilation Timeline**: 24-hour diurnal schedule beginning at actual forecast start, using full ISO timestamps for each slot to avoid cross-day index mixing, highlighting thermal inversion risk as a diurnal heuristic.
   - Evidence-based indoor practices and personalized 24-Hour AirShield routine powered by Gemini.

3. **IMPACT LAB — Choice-to-Impact Simulator**:
   - Compares existing habits against sustainable alternatives across Transport, Cooking & Heating, Waste Management, and Household Idling.
   - Deterministic calculations of monthly and yearly $\text{CO}_2\text{e}$ avoided (kg), $\text{PM}_{2.5}$ avoided at source (grams), and cost saved (₹).
   - Metro transit alternatives are enforceable on the backend, restricted to cities with active metro rail infrastructure.
   - City-specific energy and transit pricing (Mumbai, Bengaluru, Hyderabad, Chennai, Kolkata, Pune, Ahmedabad) applied dynamically rather than extrapolating Delhi costs across India.
   - Before-and-after comparison breakdown table with source citations (ARAI, CEA India, CPCB, IPCC).
   - "Explain with Gemini": Synthesizes contextual adoption guidance while strictly preserving exact numerical figures.
   - Saved scenarios drawer with authoritative backend recalculation and session persistence.

4. **COMMUNITY ACTION — Clean-Air Network**:
   - Community organization hub (RWAs, Housing Societies, Schools, Resident Groups).
   - Clean empty state on fresh installation; no fictional housing societies or RWAs are auto-created.
   - Explicitly labelled read-only demonstration dataset available on user request.
   - **Audited Community Impact Ledger**: Live audit of total initiatives, completed tasks, leaf waste diverted, and carpool trips. Completed tasks alone never imply fabricated quantities; user-reported numbers are tracked separately from historical records.
   - **Independent Verification Disabled**: Independent verification is completely disabled for this release. Incoming API mutation attempts to set `independently_verified` are rejected with 422 Unprocessable Entity. Historical records with legacy verification are displayed with an explicit disclaimer (*"Legacy historical record — not independently verifiable in this release"*), old reviewer identities are withheld, and active verified totals remain 0.
   - **Ownership Enforcement**: Community task mutations and saved action briefs are strictly protected by session authorization.
   - **RWA Action Brief Generator**: Synthesizes formal 7-day community smog mitigation plans, assigned committee roles, and WhatsApp notice board notices using multi-model Gemini.

*Persistent Contextual AI Assistant Drawer*: Accessible via the header across all four tabs with active tab context preloaded.

---

## 4. Architecture Diagram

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

## 5. Folder Structure

```
VayuShield_AI/
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI entrypoint, middleware, health endpoint
│   ├── config.py                   # Pydantic v2 application configuration
│   ├── schemas/                    # Typed Pydantic models
│   │   ├── air_quality.py
│   │   ├── household.py
│   │   ├── impact.py
│   │   ├── community.py
│   │   └── ai.py
│   ├── api/                        # REST API Routers
│   │   ├── air_quality.py
│   │   ├── household.py
│   │   ├── impact.py
│   │   ├── community.py
│   │   └── assistant.py
│   ├── services/                   # Core Business Logic & Adapters
│   │   ├── air_quality/
│   │   │   ├── registry.py         # Indian cities & coordinates registry
│   │   │   ├── normalizer.py       # CPCB breakpoints & sub-index linear interpolation
│   │   │   ├── cpcb_provider.py    # data.gov.in / CPCB CAAQMS adapter
│   │   │   ├── openaq_provider.py  # OpenAQ API v3 adapter
│   │   │   ├── forecast_provider.py# Open-Meteo atmospheric transport model adapter
│   │   │   └── manager.py          # Unified caching & provider aggregator
│   │   ├── household/
│   │   │   └── recommendation_engine.py # CADR calculator & ventilation timeline
│   │   ├── impact/
│   │   │   ├── factors.py          # ARAI / CEA / CPCB emission factors & swap registry
│   │   │   └── impact_engine.py    # Deterministic calculation engine
│   │   ├── community/
│   │   │   └── community_service.py# Groups, actions, and verified impact ledger
│   │   └── ai/
│   │       ├── model_registry.py   # Candidate models & error classifier
│   │       ├── gemini_client.py    # Multi-model fallback client & telemetry
│   │       └── prompts.py          # Grounded prompt engineering templates
│   ├── db/                         # Persistence
│   │   ├── database.py             # SQLAlchemy 2.0 engine & session
│   │   ├── models.py               # ORM database models
│   │   └── repositories.py         # Repository pattern queries
│   └── core/
│       ├── exceptions.py           # Domain exceptions
│       ├── logging.py              # Sanitizing logger
│       └── security.py             # Rate limiter & input sanitizer
├── static/                         # Frontend SPA Assets
│   ├── index.html
│   ├── css/
│   │   └── styles.css
│   └── js/
│       └── app.js
├── tests/                          # Automated Pytest Suite
│   ├── test_aqi_normalizer.py
│   ├── test_impact_engine.py
│   ├── test_household_engine.py
│   ├── test_ai_fallback.py
│   ├── test_community_service.py
│   ├── test_api_endpoints.py
│   ├── test_benchmark_script.py
│   ├── test_cpcb_provider.py
│   ├── test_forecast_provider.py
│   ├── test_openaq_provider.py
│   ├── test_security_regressions.py
│   ├── test_security_xss.py
│   └── test_zip_manifest.py
├── scripts/
│   ├── benchmark_gemini_models.py      # Live Gemini candidate benchmark & README updater
│   ├── create_review_zip.py            # Distribution zip packager with exclusion audits
│   └── create_final_review_zip.py      # Final review package generator (preserves original)
├── docs/
│   ├── ENVIRONMENTAL_SOURCES.md    # Primary environmental science citations
│   └── ARCHITECTURE.md             # System architecture documentation
├── artifacts/
│   ├── VayuShield_AI_review.zip         # Original distribution zip package
│   └── VayuShield_AI_FINAL_REVIEW.zip   # Final reviewed distribution package
├── .env.example                    # Configuration template with placeholders
├── .gitignore
├── .gcloudignore
├── requirements.txt                # Production dependencies
├── requirements-dev.txt            # Development dependencies
├── pyproject.toml                  # Ruff, Mypy, and Pytest configuration
└── README.md
```

---

## 6. Main Application Workflows

1. **City Selection & Real AQI Ingestion**:
   - User selects an Indian city (e.g. Delhi, Gurugram, Ludhiana, Kanpur).
   - Service checks in-memory cache; if expired, queries official CPCB/data.gov.in, OpenAQ v3 ground sensors, or Open-Meteo atmospheric transport models.
   - Calculates CPCB sub-indices for $\text{PM}_{2.5}$, $\text{PM}_{10}$, $\text{NO}_2$, $\text{SO}_2$, $\text{CO}$, $\text{O}_3$ and derives the official Indian National AQI.
2. **Household Profile & Indoor CADR Analysis**:
   - User enters room dimensions ($L \times W \times H$) and optional purifier CADR.
   - Sizing engine deterministically calculates room volume and required CADR for $4.5\text{ ACH}$.
   - System renders the Adaptive Ventilation Timeline with diurnal ground inversion risk.
   - Gemini synthesizes a tailored 24-hour routine grounded in the household profile.
3. **Simulating Lifestyle Emission Swaps**:
   - User selects a habit swap (e.g., Solo Petrol Car $\to$ Metro Rail).
   - Engine calculates avoided $\text{CO}_2\text{e}$, source $\text{PM}_{2.5}$, and fuel cost savings.
   - User clicks "Explain with Gemini": AI provides contextual analysis and trade-offs while strictly retaining exact calculated figures.
4. **Community Clean-Air Network**:
   - Housing societies / RWAs view active clean-air tasks and audit verified ledger metrics.
   - User clicks "Draft RWA Clean-Air Brief": Gemini generates a structured 7-day community plan with assigned roles and notice board copy.
5. **Contextual AI Assistance**:
   - User opens the persistent assistant drawer from any tab.
   - Assistant formulates responses grounded in the current tab, location, and official health guidelines.

---

## 7. Real AQI Providers and Their Limitations

| Provider | Data Type | Authentication | Limitations / Constraints |
|---|---|---|---|
| **CPCB / data.gov.in** | Ground Monitoring Station (`OFFICIAL_CPCB`) | Optional API Key | Requires API key for direct resource queries; subject to portal rate limits. Official CPCB NAQI is declared only when verified 24h/8h regulatory averaging with $\ge 16\text{h}$ completeness and $\ge 3$ parameters (including PM) is established. |
| **OpenAQ API v3** | Ground Sensor Stations (`MONITORING_STATION`) | Mandatory API Key (`X-API-Key`) | Requires valid API key; enforces strict 25,000-metre (25 km) radius limit per OpenAQ v3 specifications. Reports indicative ground telemetry, never official CPCB NAQI. |
| **Open-Meteo Air Quality** | Atmospheric Chemical Transport Model (`MODEL_FORECAST`) | None (Free Open API) | Model grid-based estimate (CAMS/SILAM); **strictly labelled as model forecast and never presented as ground monitor**. |

---

## 8. Environmental Calculation Methodology

### CPCB Sub-Index Linear Interpolation
$$I_p = \frac{I_{HI} - I_{LO}}{B_{HI} - B_{LO}} \times (C_p - B_{LO}) + I_{LO}$$
- Breakpoints derived from official CPCB NAQI guidelines.
- Overall AQI $= \max(I_p)$ if $\ge 3$ pollutants monitored including $\text{PM}_{10}$ or $\text{PM}_{2.5}$.

### Deterministic Choice-to-Impact Formula
$$\text{Monthly CO}_2\text{e Avoided (kg)} = (\text{Baseline Factor} - \text{Alternative Factor}) \times \text{Monthly Units}$$
$$\text{Monthly PM}_{2.5}\text{ Avoided at Source (g)} = (\text{Baseline Factor} - \text{Alternative Factor}) \times \text{Monthly Units}$$
$$\text{Monthly Expense Saved (₹)} = (\text{Baseline Cost/Unit} - \text{Alternative Cost/Unit}) \times \text{Monthly Units}$$
- Annualized savings strictly calculated as $\text{Monthly} \times 12$.

### Room Clean Air Delivery Rate (CADR)
$$\text{Room Volume } V = L \times W \times H\text{ (m}^3)$$
$$\text{Required CADR } (\text{m}^3/\text{h}) = V \times 4.5\text{ ACH}$$
$$\text{Achieved ACH} = \frac{\text{Purifier CADR}}{V}$$
$$\text{Time to Clear 80\% Smoke } t_{80} = \frac{-\ln(0.20)}{\text{ACH}} \times 60 \approx \frac{96.56}{\text{ACH}}\text{ minutes}$$

---

## 9. Source-Attribution References

1. **CPCB (Central Pollution Control Board)**: *National Air Quality Index (NAQI) Technical Report & Guidelines* (2014/2015), Ministry of Environment, Forest and Climate Change, New Delhi. ([cpcb.nic.in](https://cpcb.nic.in/) / [app.cpcbccr.com](https://app.cpcbccr.com/AQI_India/)).
2. **MoHFW (Ministry of Health & Family Welfare)**: *Public Health Advisory on Winter Smog and Severe Air Pollution Episodes*, Disaster Management Cell, Nirman Bhawan, New Delhi. ([mohfw.gov.in](https://www.mohfw.gov.in/)).
3. **ARAI (Automotive Research Association of India)**: *Emission Factor Development for Indian Vehicles — BS-VI Vehicular Emission Norms*, Table 4.2: Urban Passenger Car and Two-Wheeler Drive Cycles. ([araiindia.com](https://www.araiindia.com/)).
4. **CEA (Central Electricity Authority)**: *CO2 Baseline Database for the Indian Power Sector, User Guide Version 19*, Ministry of Power, Table 1: Combined Margin Emission Factor ($0.716\text{ kg CO}_2/\text{kWh}$). ([cea.nic.in](https://cea.nic.in/)).
5. **DMRC (Delhi Metro Rail Corporation)**: *Greenhouse Gas Inventory & Annual Sustainability Report 2023*, Chapter 3: Clean Mobility and Modal Shift Carbon Offsets ($0.018\text{ kg CO}_2\text{e/passenger-km}$). ([delhimetrorail.com](https://www.delhimetrorail.com/)).
6. **ICMR & CPCB**: *Comprehensive Study on Air Pollution and Greenhouse Gases in Delhi (Chapter 5) & Household Solid Fuel Indoor Exposure Analysis (Table 3)*, IIT Kanpur & CPCB Research Report. ([cpcb.nic.in](https://cpcb.nic.in/)).
7. **PCRA (Petroleum Conservation Research Association)**: *Vehicle Idling Fuel Loss and Tailpipe Emission Inventory at Urban Traffic Intersections*, Ministry of Petroleum and Natural Gas, Table 2. ([pcra.org](https://www.pcra.org/)).

*Detailed primary documentation and system boundaries available in [docs/ENVIRONMENTAL_SOURCES.md](docs/ENVIRONMENTAL_SOURCES.md).*

---

## 10. AI Model Architecture

VayuShield AI utilizes the official Google GenAI Python SDK (`google-genai==2.34.0`). The system implements server-side generation with sequential candidate fallback:

```
[User Request]
       │
       ▼
[Primary: gemini-3.8-flash] ──(Success)──► [Exact Attribution & Telemetry]
       │
       ├──(Transient Failure: Timeout, 503, 500)
       ▼
[Fallback 1: gemini-3.6-flash] ──(Success)──► [Exact Attribution & Telemetry]
       │
       ├──(Transient Failure)
       ▼
[Fallback 2: gemini-3.5-flash-lite] ──(Success)──► [Exact Attribution & Telemetry]
       │
       ├──(All Exhausted)
       ▼
[Honest Service Error] (Never fakes AI response)
```

**Permanent Failure Guard**: The system never cascades on `401 Unauthorized` (invalid API key), `403 Forbidden`, `400 Bad Request`, or content safety blocks.

---

## 11. Primary and Fallback Model Configuration

Configuration is managed centrally via environment variables:

```bash
GEMINI_API_KEY=your_actual_api_key_here
GEMINI_PRIMARY_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODELS=gemini-3.6-flash,gemini-3.5-flash-lite
GEMINI_TIMEOUT_SECONDS=12.0
```

---

## 12. Real Response Attribution and Latency Methodology

Every AI generation captures high-precision wall-clock latency using `time.perf_counter()` and exposes:

```json
{
  "content": "...",
  "metadata": {
    "model_requested": "gemini-3.8-flash",
    "model_used": "gemini-3.8-flash",
    "provider_version": "gemini-3.8-flash-001",
    "latency_ms": 1420,
    "total_latency_ms": 1420,
    "fallback_used": false,
    "attempts": [
      {
        "model": "gemini-3.8-flash",
        "latency_ms": 1420,
        "status": "success"
      }
    ],
    "status": "success"
  }
}
```

The frontend displays an expandable attribution pill:
`Answered by Gemini 3.8 Flash · 1.42 seconds`

---

## 13. Live Gemini Model Benchmarks

<!-- GEMINI_BENCHMARK_START -->
Live model benchmark not yet executed.
<!-- GEMINI_BENCHMARK_END -->

To run live generation benchmark against your configured Gemini API key:
```powershell
.\.venv\Scripts\python.exe scripts/benchmark_gemini_models.py --live --trials 3
```

---

## 14. Python Virtual Environment Setup

**Mandatory Rule**: All dependencies are installed exclusively inside `.venv`. Never install packages globally.

On Windows PowerShell:
```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

Verify the active interpreter:
```powershell
.\.venv\Scripts\python.exe -c "import sys; print(sys.executable)"
# Output must point inside .venv
```

---

## 15. Dependency Versions

Tested and reproducible with Python 3.14.8 on Windows x64:

| Package | Pinned Version | Purpose |
|---|---|---|
| `fastapi` | `==0.165.0` | High-throughput asynchronous web API framework |
| `uvicorn[standard]` | `==0.54.0` | ASGI server |
| `pydantic` | `==2.14.3` | Strong data validation and serialization |
| `sqlalchemy` | `==2.0.58` | ORM & database persistence |
| `google-genai` | `==2.34.0` | Official Google GenAI Python SDK |
| `httpx` | `==0.28.1` | Asynchronous HTTP client for external AQI APIs |
| `python-dotenv` | `==1.2.4` | Environment variable management |
| `pytest` | `==9.2.0` | Automated testing framework |
| `pytest-asyncio` | `==1.5.0` | Async testing extension |
| `ruff` | `==0.17.5` | Ultra-fast linter and formatter |
| `mypy` | `==2.4.1` | Static type checker |
| `radon` | `==6.0.1` | Cyclomatic complexity analyzer |

---

## 16. Test Commands and Actual Results

### Pytest Test Suite & Coverage
Execute the complete test suite:
```powershell
.\.venv\Scripts\python.exe -m pytest -v --tb=short
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
```
**Actual Result**: `132 passed, 1 warning in 17.51s (100% pass rate)` across 13 test modules. Statement coverage: `83%` (2,529 total statements, 2,097 covered, 432 misses).  
*Warnings*: Exactly 1 StarletteDeprecationWarning (`fastapi.testclient using httpx is deprecated; install httpx2`); 0 resource warnings, 0 unclosed database connections.

### Ruff Linter & Formatter
```powershell
.\.venv\Scripts\ruff.exe check app tests scripts
.\.venv\Scripts\ruff.exe format --check .
```
**Actual Result**: `All checks passed! 0 errors, 72 files compliant.`

### Mypy Type Checker
```powershell
.\.venv\Scripts\python.exe -m mypy app tests
```
**Actual Result**: `Success: no issues found in 58 source files`

### Radon Cyclomatic Complexity
```powershell
.\.venv\Scripts\python.exe -m radon cc app -s -a
```
**Actual Result**: `216 blocks analyzed. Average complexity: A (4.58). 0 Grade-F blocks, 1 Grade-E block (AirQualityService.get_air_quality [E 31]), and 3 Grade-D blocks across the analysed application.`  
*Disclosed complex routines*: `CPCBProvider._parse_time_records` [D 29], `AirQualityService.get_air_quality` [E 31], `OpenAQProvider._extract_sensor_pollutant` [D 24], `OpenMeteoForecastProvider._parse_single_hourly_record` [D 21], with `_sum_leaf_metrics` [C 15] decomposed from monolithic methods and `get_community_ledger` at [A 4].

### Frontend JavaScript Syntax
```powershell
node --check static/js/app.js
```
**Actual Result**: `Syntax Valid (exit code 0)`

---

## 17. Security and Privacy Approach

- **API Keys**: Stored exclusively on the backend in `.env`; never exposed to browser clients.
- **Server-Issued Session Security**: Cryptographically signed HMAC-SHA256 tokens (`vs_{hex}_{timestamp}_{sig}`) issued exclusively by `/api/session` and verified on every mutation. Tokens enforce a strict 30-day expiration window. Unsigned, client-invented session tokens are rejected.
- **Session Cookie Delivery**: Session tokens are automatically delivered as `HttpOnly`, `SameSite=Lax` cookies from `/api/session`.
- **Household Data Consent**: When `consent_given=False`, sensitive demographics (family size, commute distances, children/elderly/respiratory vulnerabilities) are never stored in the database and never transmitted to external AI providers. Transient CADR and timeline recommendations operate in-memory with explicit privacy disclosures.
- **Community Group Ownership**: Community actions and status changes strictly enforce creator session authorization; unauthorized clients cannot edit tasks.
- **Audit Verification Integrity**: Independent verification is completely disabled for this release. User-reported tasks cannot self-award verification; API attempts to submit `independently_verified` are rejected with 422 Unprocessable Entity.
- **Rate Limiting**: Sliding window in-memory limiter protecting endpoints against flood abuse.
- **Input Sanitization**: User inputs sanitized against XSS and control character injection.
- **Security Headers**: Enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and strict referrer policy.
- **Logging Sanitization**: Sensitive credential patterns redacted from log streams.
- **CSRF & Origin Protection**: Origin validation on mutating requests (POST/PUT/PATCH/DELETE) with configurable `ALLOWED_ORIGINS`. Production startup strictly requires explicit, secure HTTPS `ALLOWED_ORIGINS` (rejects localhost, loopback, and dev defaults). Cookie-authenticated requests require a valid CSRF token without bypass.
- **Production Startup Validation**: Application refuses to start in production mode with weak, missing, or default session secrets (SESSION_SECRET must be ≥32 characters). Independent verification is disabled for this release.
- **Durable Database Recommendation**: Local SQLite storage (`/app/data/vayushield.db`) is ephemeral on multi-instance Cloud Run containers. Configure `DATABASE_URL` to managed PostgreSQL for multi-instance production.
- **Session Revocation**: Server-side session revocation via `POST /api/session/revoke` with in-memory revocation store.
- **Health Probes**: Kubernetes-compatible liveness (`/livez`) and readiness (`/readyz`) endpoints with database connectivity checks.
- **Right to Erasure**: `DELETE /api/household/profile` endpoint allows users to permanently remove their household data.
- **Security Regression Suite**: 35 dedicated security and regression tests in `test_security_regressions.py` (26 numbered regression tests + 2 stale-cache provenance tests + 7 production origin validation tests) plus 3 XSS tests covering session forgery, CSRF bypass, unauthorized mutations, disabled independent verification, production origin enforcement, stale cache age/provenance recalculation, timezone manipulation, and consent enforcement.

---

## 18. Deployment and Database Documentation

### Supported Database Engine
- **SQLite 3**: Default embedded relational database (`sqlite:///./vayushield.db`). Fully supported out-of-the-box with SQLAlchemy 2.0 ORM. On application startup, `init_db()` executes `Base.metadata.create_all()` to create tables if they do not exist and applies narrow SQLite PRAGMA table inspections to add optional columns (`verified_by_reviewer_id`, etc.). This is a lightweight initialization mechanism, not a full migration engine like Alembic; column drops, renames, and type migrations require manual schema updates or resets.
- **PostgreSQL Note**: While SQLAlchemy models are compatible with PostgreSQL schemas, PostgreSQL network drivers (`psycopg2` or `asyncpg`) are not bundled in the default environment. Running with PostgreSQL requires installing an external driver in your deployment container.

### Local Development
```powershell
# Copy environment template
Copy-Item .env.example .env
# Edit .env and insert your GEMINI_API_KEY

# Start application server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open [http://localhost:8000](http://localhost:8000) in your web browser.

### Production Deployment (ASGI / Uvicorn)
The verified and supported deployment method is direct ASGI execution with Uvicorn inside the dedicated virtual environment:
```powershell
# Production startup with environment variables configured
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```
*Note on Containerization*: Docker / Cloud Run container deployment instructions have been removed from verified production documentation because Docker is not installed in the local validation environment. Only the local Uvicorn ASGI server has been verified.

---

## 19. Known Limitations

1. **Physical Sensor Density**: In non-metro Indian cities, continuous ground monitoring stations (CAAQMS) may be sparse. The platform falls back to Open-Meteo atmospheric chemical transport models (`MODEL_FORECAST`) and explicitly identifies the data source.
2. **CADR Sizing Assumptions**: CADR calculations assume standard ceiling height (3.0m) and closed window conditions; natural air leakage increases required CADR.
3. **GRAP Jurisdiction**: Delhi-NCR Graded Response Action Plan (GRAP) orders apply strictly to the National Capital Region and are not extrapolated to other states.
4. **Database Driver Scope**: SQLite 3 is the verified local engine; external PostgreSQL deployments require bundling an appropriate client driver (e.g. `psycopg2-binary`).

---

## 20. Demo Walkthrough

1. **Open the Studio**: Navigate to [http://localhost:8000](http://localhost:8000).
2. **Tab 1 (AIR PULSE)**: Select "Delhi" or "Ludhiana". Observe live CPCB AQI, dominant pollutant, pollutant breakdown cards, and the 24-hr atmospheric forecast.
3. **Tab 2 (HOME SHIELD)**: Enter room dimensions (e.g., 4m $\times$ 3.5m) and purifier CADR. Note the achieved ACH and time to clear smoke. Review the 24-hr ventilation timeline showing morning vs midday dispersion windows.
4. **Tab 3 (IMPACT LAB)**: Select "Solo Petrol Car to Metro Rail" and slide to 400 km/month. Note the deterministic results: $54.8\text{ kg CO}_2\text{e}$ avoided, $12\text{ g PM}_{2.5}$ avoided, and $₹1,484$ saved. Click "Explain with Gemini" to view contextual trade-offs.
5. **Tab 4 (COMMUNITY ACTION)**: Select "Mayur Vihar Phase 1 RWA". Review the audited ledger. Click "Mark Completed" on an action item and observe immediate ledger metric updates. Click "Draft RWA Clean-Air Brief" to generate a community plan.
6. **Contextual AI Assistant**: Click "AI Assistant" in the header from any tab. Ask a question and inspect the exact model attribution badge.

