"""scheduler/slot_booking.py
Smart appointment booking with Google OR-Tools (CP-SAT).

Given the day's appointment requests, choose a (doctor, slot) for each so that expected work is
spread evenly. Each request counts as  predicted_duration x (1 - no_show_probability), and the
walk-in stream we expect all day is added as background load. Up to 2 patients may share a slot,
which is how high no-show-risk patients get safely overbooked.

Compares three booking methods, each combined with the baseline and the optimized dispatch:
  random  : slots handed out without coordination (what generate_day does)
  even    : simple heuristic, spread requests evenly across the slot grid
  solver  : CP-SAT, uses predictions and no-show risk

Run from the project root (after train_models.py):  python scheduler/slot_booking.py
"""
import os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("simulator", "models", "scheduler"):
    sys.path.insert(0, os.path.join(HERE, "..", sub))
from generate_day import generate_day, make_slots, N_DOCTORS, SLOT_MIN, DAY_END, LUNCH, N_WALKINS
from wait_estimator import predict_durations, VISIT_CODE
from clinic_sim import run_policy, summarize
from tree_model import load_tree_model

NS_FEATURES = ["lead_days", "prev_no_shows", "day_of_week", "age", "visit_code", "scheduled_time"]
WALKIN_MIN = 8.5        # assumed average walk-in consultation length (minutes)
MAX_PER_SLOT = 2        # overbooking limit
TIME_SLOPE = 0.0004     # same late-day slowdown the generator uses
NOMINAL_T = 240         # slot time is unknown while booking, so predictions use mid-day

dur_model = load_tree_model(os.path.join(HERE, "..", "models", "duration_model.json"))
ns_model = load_tree_model(os.path.join(HERE, "..", "models", "no_show_model.json"))


def expected_loads(day):
    """Expected work (minutes) for each appointment request = predicted duration x P(shows up)."""
    a = day[day["patient_type"] == "appointment"].copy()
    d = a.assign(arrival_time=NOMINAL_T)
    pred = predict_durations(dur_model, d)
    X = np.column_stack([
        a["lead_days"].to_numpy(dtype=float),
        a["prev_no_shows"].to_numpy(dtype=float),
        a["day_of_week"].to_numpy(dtype=float),
        a["age"].to_numpy(dtype=float),
        a["visit_type"].map(VISIT_CODE).to_numpy(dtype=float),
        np.full(len(a), float(NOMINAL_T)),
    ])
    p_no = ns_model.predict_proba(X)[:, 1]
    return pred * (1 - p_no)


def walkin_background(times):
    """Expected walk-in work per doctor per slot (minutes), from the known arrival pattern."""
    per_min = lambda t: (0.6 * N_WALKINS / LUNCH[0]) if t < LUNCH[0] else (0.4 * N_WALKINS / 150)
    return [per_min(t) * SLOT_MIN / N_DOCTORS * WALKIN_MIN for t in times]


def solve_booking(loads, slots=None, time_limit=4.0, seed=0):
    """Returns a list of (doctor, slot_time), one per request.
    slots: optional set of slots the solver may use (it then only decides WHO gets which slot)."""
    from ortools.sat.python import cp_model

    times = sorted({t for _, t in make_slots()})
    K, n = len(times), len(loads)
    L = [int(round(10 * x)) for x in loads]                       # tenths of a minute
    W = [int(round(10 * w)) for w in walkin_background(times)]
    cap = 10 * SLOT_MIN
    allowed = set(slots) if slots is not None else {(d, t) for d in range(N_DOCTORS) for t in times}
    limit = MAX_PER_SLOT if slots is None else 1

    m = cp_model.CpModel()
    x = {(r, d, k): m.NewBoolVar(f"x{r}_{d}_{k}")
         for r in range(n) for d in range(N_DOCTORS) for k in range(K) if (d, times[k]) in allowed}
    for r in range(n):
        m.AddExactlyOne(v for (rr, d, k), v in x.items() if rr == r)

    obj, backlog = [], {}
    for d in range(N_DOCTORS):
        for k in range(K):
            here = [r for r in range(n) if (r, d, k) in x]
            m.Add(sum(x[r, d, k] for r in here) <= limit)
            tot = m.NewIntVar(0, 4000, f"tot{d}_{k}")
            m.Add(tot == W[k] + sum(L[r] * x[r, d, k] for r in here))
            sq = m.NewIntVar(0, 4000 * 4000, f"sq{d}_{k}")
            m.AddMultiplicationEquality(sq, [tot, tot])           # squared load -> spreads work evenly
            b = m.NewIntVar(0, 20000, f"b{d}_{k}")                # backlog carried to the next slot
            m.Add(b >= (backlog[d, k - 1] if k else 0) + tot - cap)
            backlog[d, k] = b
            obj += [sq, 50 * b]
    m.Minimize(sum(obj))

    # warm start from the even-spread schedule, so the solver always has a good answer to improve on
    start = list(slots) if slots is not None else even_booking(n)
    for (r, d, k), v in x.items():
        m.AddHint(v, int(start[r] == (d, times[k])))

    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = time_limit
    s.parameters.random_seed = seed
    s.parameters.num_workers = 4
    status = s.Solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("no booking found")
    out = [None] * n
    for (r, d, k), v in x.items():
        if s.Value(v):
            out[r] = (d, times[k])
    return out


def even_booking(n):
    """Heuristic: spread requests evenly over the whole slot grid (ordered by time, then doctor)."""
    grid = sorted(make_slots(), key=lambda s: (s[1], s[0]))
    idx = np.linspace(0, len(grid) - 1, n).round().astype(int)
    return [grid[i] for i in idx]


def rebook(day, slots):
    """Move the day's appointment patients to new slots. Same patients, same no-shows."""
    out = day.copy()
    idx = out.index[out["patient_type"] == "appointment"]
    old_arr = out.loc[idx, "arrival_time"].to_numpy(float)
    offset = old_arr - out.loc[idx, "scheduled_time"].to_numpy(float)   # how early/late they turn up
    doc = np.array([s[0] for s in slots])
    t = np.array([s[1] for s in slots], float)
    new_arr = np.maximum(0, t + offset)
    out.loc[idx, "doctor_id"] = doc
    out.loc[idx, "scheduled_time"] = t
    out.loc[idx, "arrival_time"] = new_arr
    out.loc[idx, "duration"] = out.loc[idx, "duration"].to_numpy(float) * (1 + TIME_SLOPE * new_arr) / (1 + TIME_SLOPE * old_arr)
    return out.sort_values("arrival_time").reset_index(drop=True)


def evaluate(n_days=40, seed0=30000):
    import pandas as pd

    rows = []
    for k in range(n_days):
        day = generate_day(seed0 + k)
        n_app = int((day["patient_type"] == "appointment").sum())
        even = even_booking(n_app)
        variants = {
            "random": day,
            "even": rebook(day, even),
            # solver keeps the evenly spaced slots and decides WHO gets which slot
            "even+solver": rebook(day, solve_booking(expected_loads(day), slots=even, time_limit=2)),
        }
        for name, dd in variants.items():
            dd["pred_duration"] = predict_durations(dur_model, dd)
            for policy in ("baseline", "optimized"):
                m = summarize(run_policy(dd, policy))
                m.update(booking=name, dispatch=policy, day=k)
                rows.append(m)
    df = pd.DataFrame(rows)
    cols = ["avg_wait", "p90_wait", "max_wait", "appointment_wait", "walk_in_wait", "emergency_wait"]
    t = df.groupby(["booking", "dispatch"])[cols].mean()
    t = t.loc[[("random", "baseline"), ("random", "optimized"),
               ("even", "optimized"), ("even+solver", "optimized")]]
    print(f"\n{n_days} simulated days (minutes). First row is the 'no system' clinic.\n")
    print(t.round(2).to_string())
    print("\nChange vs the 'no system' clinic (%):")
    print(((t / t.iloc[0] - 1) * 100).round(0).to_string())

    # paired day-by-day differences in average wait, with standard error
    p = df[df["dispatch"] == "optimized"].pivot(index="day", columns="booking", values="avg_wait")
    print("\nPaired difference in average wait (optimized dispatch), mean +/- std error:")
    for a, b in (("even", "random"), ("even+solver", "even"), ("even+solver", "random")):
        d = p[a] - p[b]
        print(f"  {a} minus {b}: {d.mean():+.2f} +/- {d.std() / np.sqrt(len(d)):.2f} min")


if __name__ == "__main__":
    evaluate()