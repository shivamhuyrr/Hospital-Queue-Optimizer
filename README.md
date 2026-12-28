# Hospital Queue & Appointment Optimizer

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An end-to-end clinical queue simulation, machine-learning forecasting, constraint-based appointment booking, and live side-by-side operations dashboard comparing a traditional clinic (**Baseline**) against an AI-assisted clinic (**Optimized**).

Both simulated clinics process the **exact same patients**, arrival offsets, consultation durations, and real-time disruptions (`emergency`, `walk-in`, and `doctor away` outages), so improvements are measured apples-to-apples.

## What It Does

| Capability | Baseline ("No System") | Optimized ("Smart System") |
| --- | --- | --- |
| **Appointment Booking** | Random uncoordinated slots | Even-spread grid or OR-Tools CP-SAT booking weighted by expected load `duration × (1 − P(no-show))` |
| **Walk-in & Emergency Dispatch** | Pick shortest visible line and stay pinned to that doctor | Single shared pool; dispatched dynamically to whichever doctor frees up first |
| **Queue Ordering** | FIFO per doctor (emergencies jump ahead) | Emergencies first, then aged arrival + booked priority bonus + Shortest Processing Time (SPT) using ML predictions |
| **Disruption Re-planning** | Patients remain stuck behind an away doctor | Immediate rerouting when a doctor is away, plus idle-doctor steal after `STEAL_AFTER` minutes |
| **Patient Wait ETAs** | None | Monte Carlo 10th–90th percentile wait-time ranges (`WaitEstimator` / `LiveClinic.forecast`) without peeking at true durations |

## Architecture

```mermaid
flowchart LR
    subgraph UI["React + Vite Dashboard"]
        A[Live Clinic] --> C[ClinicPanel / WaitChart]
        A --> D[Analytics & How It Works]
    end

    subgraph API["FastAPI Backend (api/main.py)"]
        E[Session + Lock] --> F[Baseline LiveClinic]
        E --> G[Optimized LiveClinic]
    end

    subgraph ML["ML + Optimization"]
        H[XGBoost Duration Regressor]
        I[XGBoost No-Show Classifier]
        J[OR-Tools CP-SAT Booking]
        K[Monte Carlo ETA Forecast]
    end

    subgraph CORE["Simulation Core"]
        L[Synthetic Day Generator]
        M[Batch Simulator / Benchmarks]
    end

    UI -->|/api/*| API
    E --> L
    J --> H
    J --> I
    G --> K
    K --> H
    K --> I
    M --> H
    M --> L
```

## How the Optimized Clinic Works

1. **Synthetic day generation** (`simulator/generate_day.py`) creates 65 booked appointments, 60 walk-ins, and 1–2 emergencies across 3 doctors (09:00–19:00, lunch 13:00–14:00) with hidden ground-truth rules for duration and no-show risk.
2. **Booking** (`scheduler/slot_booking.py`) either spreads appointments evenly or assigns them with CP-SAT to balance expected work across doctors and slots, allowing safe overbooking of high no-show-risk patients.
3. **Queue dispatch** (`scheduler/clinic_sim.py`, mirrored by `api/live_clinic.py`) uses a priority key of emergency status, arrival time, booked priority bonus, and predicted consultation length. The optimized clinic reroutes patients immediately when a doctor is away and lets idle doctors steal booked patients after 10 minutes.
4. **ETA forecasting** (`api/live_clinic.py` → `LiveClinic.forecast`) forks the live clinic and runs Monte Carlo replays using predicted durations and no-show probabilities only.
5. **Live engine equivalence** is enforced by `tests/test_live_equivalence.py`, which checks that incremental stepping produces the same start times as the batch simulator.

## Benchmarks

All benchmark scripts are seeded and reproducible from the repository root after installing `requirements-dev.txt`.

### Dispatch benchmark — 200 simulated days (`python scheduler/clinic_sim.py`)

| Metric (minutes) | Normal day: Baseline | Normal day: Optimized | Change | Doctor away 11:00–12:30: Baseline | Doctor away: Optimized | Change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Average wait | 6.05 | 5.35 | **−11.5%** | 13.27 | 10.43 | **−21.4%** |
| P90 wait | 15.72 | 13.82 | **−12.1%** | 31.79 | 24.01 | **−24.5%** |
| Max wait | 47.39 | 40.67 | **−14.2%** | 98.76 | 63.92 | **−35.3%** |
| Appointment wait | 7.28 | 4.95 | **−32.1%** | 16.51 | 8.07 | **−51.1%** |
| Walk-in wait | 4.94 | 5.68 | +15.1% | 10.58 | 12.59 | +19.0% |
| Emergency wait | 7.56 | 6.28 | **−16.9%** | 8.62 | 6.77 | **−21.4%** |

The optimized policy prioritizes booked patients and emergencies; walk-in waits rise slightly on average in exchange for much lower overall and worst-case waits, especially during a doctor outage.

### Booking + dispatch benchmark — 40 simulated days (`python scheduler/slot_booking.py`)

| Booking | Dispatch | Avg wait | P90 wait | Max wait | Appointment | Walk-in | Emergency |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Random | Baseline ("no system") | 6.13 | 15.81 | 50.70 | 7.55 | 4.87 | 6.78 |
| Random | Optimized | 5.35 | 13.63 | 39.32 | 5.10 | 5.57 | 5.54 |
| Even spread | Optimized | 4.99 | 12.86 | 37.35 | 4.70 | 5.26 | 5.29 |
| Even + CP-SAT | Optimized | 4.94 | 12.80 | 37.55 | 4.66 | 5.17 | 5.90 |

Paired day-by-day differences in average wait (optimized dispatch): even spread minus random **−0.36 ± 0.27 min**, even+CP-SAT minus even **−0.05 ± 0.19 min**. In this small 40-day benchmark the CP-SAT assignment improves on even spacing only marginally; the largest, most consistent gains come from the optimized dispatch policy.

### ETA calibration (`python models/evaluate_estimator.py`)

On 40 fresh simulated days (4,540 patients; 2,747 with someone ahead of them in the queue):

- Calibrated duration spread: `sigma = 0.34`
- Mean absolute error: **3.3 min** for the Monte Carlo estimator vs **6.2 min** for a naive "people ahead × 9 min" estimate
- Actual wait fell inside the displayed 10th–90th percentile range **73%** of the time (nominal target ≈ 80%), with an average range width of 9.4 min

## Repository Structure

```text
Hospital-Queue-Optimizer/
├── api/
│   ├── live_clinic.py           # Incremental live clinic engine + Monte Carlo ETA forecasting
│   └── main.py                  # FastAPI backend comparing baseline vs. optimized clinics
├── app.py                       # Root ASGI entrypoint for Vercel's FastAPI preset
├── frontend/                    # React + Vite live operations dashboard
│   ├── src/
│   │   ├── api.js               # API client for /api/*
│   │   ├── App.jsx              # Control bar, KPI deltas, layout, tabs
│   │   └── components/
│   │       ├── ClinicPanel.jsx    # Doctor stations, active consult progress, queues, shared pool
│   │       ├── WaitChart.jsx      # Real-time SVG wait-time trajectory chart
│   │       ├── AnalyticsView.jsx  # Wait breakdowns, doctor workload, live ML ETAs
│   │       └── GuideView.jsx      # In-app explanation + one-click outage demo
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── models/
│   ├── train_models.py          # Trains XGBoost duration regressor & no-show classifier on 400 synthetic days
│   ├── tree_model.py            # NumPy-only inference for exported JSON tree ensembles
│   ├── wait_estimator.py        # Monte Carlo queue replay wait-time range estimator
│   ├── evaluate_estimator.py    # Calibrates duration spread (sigma) and evaluates ETA coverage
│   ├── duration_model.json      # Pre-trained duration model (XGBoost trees exported to JSON)
│   └── no_show_model.json       # Pre-trained no-show model (XGBoost trees exported to JSON)
├── scheduler/
│   ├── clinic_sim.py            # Batch event-loop simulator & 200-day policy benchmark
│   └── slot_booking.py          # OR-Tools CP-SAT slot optimizer & 40-day booking benchmark
├── simulator/
│   ├── generate_day.py          # Synthetic clinic day generator (3 doctors, 09:00–17:00, lunch 13:00–14:00)
│   └── baseline.py              # Standalone baseline simulator
├── tests/
│   ├── test_live_equivalence.py    # Verifies LiveClinic matches batch clinic_sim exactly
│   ├── test_api.py                 # FastAPI endpoint & lifecycle tests
│   └── test_models_and_booking.py  # WaitEstimator & CP-SAT booking unit tests
├── Dockerfile                   # Multi-stage build: React UI + FastAPI in one image
├── vercel.json                  # Vercel build command + function exclusions
├── pytest.ini
├── requirements.txt             # Runtime dependencies only
├── requirements-dev.txt         # Training, tests, and benchmark dependencies
└── LICENSE
```

## Quick Start

**Prerequisites:** Python 3.11+ (tested on 3.13) and Node.js 20+ (tested on 22).

### 1. Python Environment

```powershell
# From the repository root
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Runtime app only
pip install -r requirements.txt

# Or all dev dependencies (tests, benchmarks, model training)
pip install -r requirements-dev.txt

# Optional: retrain XGBoost and re-export the JSON tree models
# (pre-trained models are already included in models/*.json)
python models/train_models.py
```

Model training needs `xgboost` and `scikit-learn`; serving does not. `train_models.py` exports the fitted boosters to compact JSON (`models/duration_model.json`, `models/no_show_model.json`), and `models/tree_model.py` evaluates them with NumPy at ~1e-5 parity. This keeps the production bundle small enough for serverless deployment.

On macOS/Linux, activate the environment with `source .venv/bin/activate` instead.

### 2. Build the Frontend & Run the Full-Stack App

```powershell
cd frontend
npm install
npm run build
cd ..

# Starts FastAPI + serves the built React UI at http://127.0.0.1:8000
uvicorn api.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) for the live dashboard, or [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive OpenAPI docs.

For frontend hot-reload development, run `uvicorn api.main:app --reload` in one terminal and `npm run dev` inside `frontend/` in another (Vite proxies `/api/*` to `127.0.0.1:8000`).

### 3. Benchmarks & Tests

```powershell
# Run all tests (live/batch equivalence, API lifecycle, estimator & booking)
python -m pytest -q

# Run 200-day dispatch benchmark (normal day + doctor outage)
python scheduler/clinic_sim.py

# Run 40-day booking + dispatch benchmark (random vs even vs CP-SAT)
python scheduler/slot_booking.py

# Evaluate Monte Carlo wait-time estimator calibration
python models/evaluate_estimator.py
```

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check (`{"status": "ok", "session_active": bool}`) |
| `POST` | `/api/start` | Start or reset a simulation session (`{"seed": 42, "booking": "even" \| "solver"}`) |
| `GET` | `/api/state` | Current clock, events, doctor stations, queues, shared pool, metrics, and ETAs |
| `POST` | `/api/tick` | Advance the clock by `minutes` (`0`–`120`, e.g. `{"minutes": 5}`) |
| `POST` | `/api/finish` | Fast-forward the clinic day through closing (`19:00`) |
| `POST` | `/api/emergency` | Inject an emergency patient into both clinics at the current time |
| `POST` | `/api/walkin` | Inject a walk-in patient into both clinics at the current time |
| `POST` | `/api/doctor_away` | Mark a doctor (`0`–`2`) away for `minutes` (`1`–`240`) and trigger re-planning |

Request bodies are validated (seed range, slot mode, tick range, doctor index, outage duration), and in-memory session mutations are guarded by a lock.

## Testing

`python -m pytest` runs 15 tests covering:

- exact equivalence between the incremental `LiveClinic` and the batch `run_policy` engine (normal, outage, and small-tick stepping)
- FastAPI session lifecycle, request validation, health check, disruptions, CP-SAT startup, and patient label consistency
- wait estimator output shape/monotonicity, booking/rebooking preservation, and CP-SAT slot assignment

## Deployment Notes

- **Single process:** session state lives in memory, so run one Uvicorn worker (no `--workers` flag) or deploy a single container instance.
- **Docker:**

  ```bash
  docker build -t hospital-queue-optimizer .
  docker run -p 8000:8000 hospital-queue-optimizer
  ```

  The multi-stage `Dockerfile` builds the React dashboard and serves it together with the FastAPI API.
- **Vercel:** deploy with zero config beyond the included `vercel.json` (builds the React UI into `frontend/dist`) and `app.py` (FastAPI entrypoint). `api.main.app` serves the SPA via `app.frontend(...)`; Vercel's FastAPI preset detects and bundles the root `app.py` with runtime dependencies from `requirements.txt`. `excludeFiles` keeps tests, notebooks, node_modules, and dev tooling out of the function bundle (runtime deps total roughly 250 MB including OR-Tools, under the 500 MB limit). Because sessions are stored in memory, all requests in a session must hit the same warm function instance; expect state resets on cold starts.

## License

This project is licensed under the [MIT License](LICENSE).
