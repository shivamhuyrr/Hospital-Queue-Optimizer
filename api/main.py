"""api/main.py
Backend for the demo. It runs TWO clinics on the same patients, side by side:
  baseline   : no system
  optimized  : even-spread booking + shared pool dispatch + live re-planning + ETA ranges
Events you trigger (emergency, walk-in, doctor away) hit both, so the difference is visible.

Run from the project root:   uvicorn api.main:app --reload
Docs and try-it page:        http://127.0.0.1:8000/docs
"""
import os, sys, threading
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from live_clinic import LiveClinic
import slot_booking as sb                                  # reuses the trained models + even booking
from generate_day import generate_day, true_duration
from wait_estimator import predict_durations

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

MAX_TIME = 600.0     # the demo clock stops here (minutes since 9:00)
DAY_END = 480.0
LUNCH = [240.0, 300.0]
FRONTEND_DIST = os.path.join(HERE, "..", "frontend", "dist")

app = FastAPI(title="Hospital Queue & Appointment Optimizer")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class StartReq(BaseModel):
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    booking: Literal["even", "solver"] = "even"


class TickReq(BaseModel):
    minutes: float = Field(default=5.0, ge=0.0, le=120.0)


class AwayReq(BaseModel):
    doctor: int
    minutes: float = 60.0


class Session:
    def __init__(self, seed, booking="even"):
        self.seed, self.now, self.events, self.booking = seed, 0.0, [], booking
        self.rng = np.random.default_rng(seed + 1)
        base = generate_day(seed)
        n_app = int((base["patient_type"] == "appointment").sum())
        slots = sb.even_booking(n_app)
        if booking == "solver":
            try:
                slots = sb.solve_booking(sb.expected_loads(base), slots=slots, time_limit=3.0, seed=seed)
            except RuntimeError:
                pass
        smart = sb.rebook(base, slots)      # same patients, better-spaced bookings
        self.clinics = {"baseline": LiveClinic(with_predictions(base), "baseline"),
                        "optimized": LiveClinic(with_predictions(smart), "optimized")}

    def log(self, text):
        self.events.append({"time": clock(self.now), "text": text})


def with_predictions(day):
    d = day.copy()
    d["pred_duration"] = predict_durations(sb.dur_model, d)
    d["p_no_show"] = 0.0
    m = d["patient_type"] == "appointment"
    if m.any():
        a = d[m]
        X = np.column_stack([
            a["lead_days"].to_numpy(dtype=float),
            a["prev_no_shows"].to_numpy(dtype=float),
            a["day_of_week"].to_numpy(dtype=float),
            a["age"].to_numpy(dtype=float),
            a["visit_type"].map({"new": 0, "follow_up": 1, "emergency": 2}).to_numpy(dtype=float),
            a["scheduled_time"].to_numpy(dtype=float),
        ])
        d.loc[m, "p_no_show"] = sb.ns_model.predict_proba(X)[:, 1]
    return d


def clock(minutes):
    m = int(minutes)
    return f"{9 + m // 60:02d}:{m % 60:02d}"


SESSION: Session | None = None
LOCK = threading.RLock()


def current():
    if SESSION is None:
        raise HTTPException(409, "No session yet. Call POST /api/start first.")
    return SESSION


def state():
    with LOCK:
        s = current()
        out = {"seed": s.seed, "booking": s.booking, "now": round(s.now, 1), "clock": clock(s.now),
               "max_time": MAX_TIME, "day_end": DAY_END, "lunch": LUNCH,
               "events": s.events[-40:], "clinics": {}}
        for name, c in s.clinics.items():
            eta = c.forecast(seed=int(s.now)) if name == "optimized" else None
            out["clinics"][name] = c.snapshot(eta)
        return out


def new_patient(kind):
    """Same random patient is added to both clinics."""
    s = current()
    age = int(np.clip(s.rng.normal(40, 18), 1, 90))
    complaints = int(s.rng.choice([1, 2, 3], p=[0.6, 0.3, 0.1]))
    visit = "emergency" if kind == "emergency" else ("new" if s.rng.random() < 0.4 else "follow_up")
    real = true_duration(s.rng, visit, age, complaints, s.now)
    X = np.array([[
        {"new": 0, "follow_up": 1, "emergency": 2}[visit],
        float(age), float(complaints), float(s.now),
    ]])
    pred = float(predict_durations(sb.dur_model, X)[0])
    return [c.add_patient(kind, visit, age, real, pred) for c in s.clinics.values()]


@app.get("/api/health")
def health():
    return {"status": "ok", "session_active": SESSION is not None}


@app.post("/api/start")
def start(req: StartReq):
    global SESSION
    with LOCK:
        seed = req.seed if req.seed is not None else int(np.random.default_rng().integers(1, 10 ** 6))
        SESSION = Session(seed, booking=req.booking)
        mode = "CP-SAT solver" if req.booking == "solver" else "even-spread"
        SESSION.log(f"Day started ({mode} booking, seed {seed}): baseline vs optimized")
        return state()


@app.get("/api/state")
def get_state():
    return state()


@app.post("/api/tick")
def tick(req: TickReq):
    with LOCK:
        s = current()
        s.now = min(s.now + req.minutes, MAX_TIME)
        for c in s.clinics.values():
            c.tick_to(s.now)
        return state()


@app.post("/api/finish")
def finish():
    with LOCK:
        s = current()
        s.now = MAX_TIME
        for c in s.clinics.values():
            c.tick_to(s.now)
        s.log("Day completed through closing")
        return state()


@app.post("/api/emergency")
def emergency():
    with LOCK:
        s = current()
        new_patient("emergency")
        s.log("EMERGENCY arrived: top priority, next free doctor takes them")
        return state()


@app.post("/api/walkin")
def walkin():
    with LOCK:
        s = current()
        new_patient("walk_in")
        s.log("Walk-in arrived")
        return state()


@app.post("/api/doctor_away")
def doctor_away(req: AwayReq):
    with LOCK:
        s = current()
        if not 0 <= req.doctor < len(next(iter(s.clinics.values())).free_at):
            raise HTTPException(400, "Unknown doctor")
        if not 0 < req.minutes <= 240:
            raise HTTPException(400, "Outage duration must be between 1 and 240 minutes")
        for c in s.clinics.values():
            c.set_away(req.doctor, req.minutes)
        s.log(f"Dr. {chr(65 + req.doctor)} away for {int(req.minutes)} min")
        return state()


if os.path.isdir(FRONTEND_DIST):
    # Literal path lets Vercel's FastAPI integration detect and serve the built SPA.
    app.frontend("/", directory="frontend/dist", fallback="index.html", check_dir=False)