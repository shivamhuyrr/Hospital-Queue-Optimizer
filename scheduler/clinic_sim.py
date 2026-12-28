"""scheduler/clinic_sim.py
One event loop, two policies, so comparisons are fair (same patients, same real durations).

baseline   : walk-ins/emergencies pick the shortest visible line; everyone is pinned to a doctor.
optimized  : walk-ins/emergencies wait in ONE shared pool and go to whichever doctor frees up first;
             booked patients keep their doctor but get a small priority bonus, and an idle doctor
             may take them if they have waited too long or their doctor is out (re-planning).

Run from the project root:  python scheduler/clinic_sim.py
"""
import os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "simulator"))
sys.path.insert(0, os.path.join(HERE, "..", "models"))
from generate_day import generate_day, N_DOCTORS, LUNCH, DAY_END
from wait_estimator import predict_durations
from tree_model import load_tree_model

STEAL_AFTER = 10.0  # minutes a booked patient waits before an idle doctor may take them
APPT_BONUS = 10.0   # booked patients are treated as if they arrived this much earlier
SPT_WEIGHT = 1.0    # shorter predicted consults move up; aging keeps long ones from starving


def in_outage(d, t, outages):
    return any(od == d and a <= t < b for od, a, b in outages)


def available_from(t, d, outages):
    """Earliest time >= t when doctor d can start a consult (skips lunch and outages)."""
    while True:
        moved = False
        if LUNCH[0] <= t < LUNCH[1]:
            t, moved = LUNCH[1], True
        for od, a, b in outages:
            if od == d and a <= t < b:
                t, moved = b, True
        if not moved:
            return t


def run_policy(day, policy, outages=()):
    """outages: list of (doctor_id, start_min, end_min) when a doctor is away."""
    smart = policy == "optimized"
    n = len(day)
    arr = day["arrival_time"].to_numpy(float)
    dur = day["duration"].to_numpy(float)
    ptype = day["patient_type"].to_numpy()
    booked = day["doctor_id"].fillna(-1).to_numpy(int)
    no_show = day["no_show"].to_numpy(bool)
    pred = day["pred_duration"].to_numpy(float) if smart and "pred_duration" in day else np.zeros(n)
    start = np.full(n, np.nan)
    served = np.full(n, np.nan)
    free_at = [0.0] * N_DOCTORS
    waiting, pin = [], {}

    def key(i):
        bonus = APPT_BONUS if smart and ptype[i] == "appointment" else 0.0
        # emergencies first; then by arrival (aged), booked bonus, and predicted consult length
        return (ptype[i] != "emergency", arr[i] - bonus + SPT_WEIGHT * pred[i])

    def ready(i, d):
        """Earliest time doctor d may take patient i, or None if not allowed."""
        p = pin[i]
        if p is None or p == d:
            return arr[i]
        if not smart:
            return None
        return arr[i] if in_outage(p, arr[i], outages) else arr[i] + STEAL_AFTER

    def candidate(d):
        r = {i: ready(i, d) for i in waiting}
        r = {i: v for i, v in r.items() if v is not None}
        if not r:
            return None
        s = available_from(max(free_at[d], min(r.values())), d, outages)
        return s, min((i for i, v in r.items() if v <= s), key=key)

    def advance(t):
        """Start every consult that can begin at or before time t, earliest first."""
        while True:
            best = None
            for d in range(N_DOCTORS):
                c = candidate(d)
                if c and (best is None or c[0] < best[0]):
                    best = (c[0], c[1], d)
            if best is None or best[0] > t:
                return
            s, i, d = best
            waiting.remove(i)
            start[i], served[i] = s, d
            free_at[d] = s + dur[i]

    for i in np.argsort(arr, kind="stable"):
        if no_show[i]:
            continue
        t = arr[i]
        advance(t)
        if ptype[i] == "appointment":
            pin[i] = int(booked[i])
        elif smart:
            pin[i] = None                                   # shared pool
        else:
            open_docs = [d for d in range(N_DOCTORS) if not in_outage(d, t, outages)] or list(range(N_DOCTORS))
            pin[i] = min(open_docs, key=lambda d: (sum(pin[j] == d for j in waiting) + (free_at[d] > t), free_at[d]))
        waiting.append(i)
    advance(float("inf"))

    out = day.copy()
    out["start_time"], out["served_by"] = start, served
    out["end_time"], out["wait_time"] = start + dur, start - arr
    return out


def summarize(df, outages=()):
    seen = df[~df["no_show"]]
    w = seen["wait_time"]
    util, idle = [], 0.0
    for d, g in seen.groupby("served_by"):
        finish = max(DAY_END, g["end_time"].max())
        away = sum(max(0, min(b, finish) - a) for od, a, b in outages if od == d)
        open_t = finish - (LUNCH[1] - LUNCH[0]) - away
        util.append(g["duration"].sum() / open_t)
        idle += open_t - g["duration"].sum()
    by = lambda t: seen[seen["patient_type"] == t]["wait_time"].mean()
    return {"avg_wait": w.mean(), "p90_wait": w.quantile(0.9), "max_wait": w.max(),
            "appointment_wait": by("appointment"), "walk_in_wait": by("walk_in"),
            "emergency_wait": by("emergency"), "doctor_idle_min": idle, "utilization": float(np.mean(util))}


def compare(n_days=200, outages=(), seed0=20000):
    model = load_tree_model(os.path.join(HERE, "..", "models", "duration_model.json"))
    rows = []
    for k in range(n_days):
        day = generate_day(seed0 + k)
        day["pred_duration"] = predict_durations(model, day)   # the optimizer only sees predictions
        for policy in ("baseline", "optimized"):
            m = summarize(run_policy(day, policy, outages), outages)
            m["policy"] = policy
            rows.append(m)
    t = pd.DataFrame(rows).groupby("policy").mean().T[["baseline", "optimized"]]
    t["change_%"] = (t["optimized"] / t["baseline"] - 1) * 100
    return t.round(2)


if __name__ == "__main__":
    print("NORMAL DAY (200 simulated days)\n", compare(), "\n")
    out = [(1, 120, 210)]
    print("DOCTOR 1 AWAY 11:00-12:30 (200 simulated days)\n", compare(outages=out))