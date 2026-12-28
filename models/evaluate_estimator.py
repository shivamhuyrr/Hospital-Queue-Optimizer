"""models/evaluate_estimator.py
Checks the wait-time estimator on fresh simulated days (seeds the models never saw).
For every patient we rebuild the queue as it looked at their arrival, predict their wait
WITHOUT peeking at real durations, then compare with the wait that actually happened.
Run from the project root after train_models.py:  python models/evaluate_estimator.py
"""
import os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "simulator"))
sys.path.insert(0, HERE)
from generate_day import generate_day
from baseline import simulate_baseline
from wait_estimator import WaitEstimator, predict_durations, format_range
from tree_model import load_tree_model

N_DAYS = 40
AVG_CONSULT = 9.0  # what a naive "people ahead x average" display would use
dur_model = load_tree_model(os.path.join(HERE, "duration_model.json"))


def calibrate_sigma(n_days=60):
    """Measure how far real durations stray from predictions (log scale)."""
    d = pd.concat([generate_day(seed=7000 + k) for k in range(n_days)])
    return float(np.std(np.log(d["duration"].values / predict_durations(dur_model, d))))


def evaluate(sigma):
    est = WaitEstimator(sigma=sigma)
    rows = []
    for k in range(N_DAYS):
        day = simulate_baseline(generate_day(seed=9000 + k))
        seen = day[~day["no_show"]].copy()
        seen["pred_duration"] = predict_durations(dur_model, seen)

        for _, g in seen.groupby("doctor_id"):
            for p in g.itertuples():
                t = p.arrival_time
                busy = g[(g.start_time <= t) & (g.end_time > t) & (g.patient_id != p.patient_id)]
                ahead = g[(g.arrival_time <= t) & (g.start_time > t)
                          & (g.start_time < p.start_time)].sort_values("start_time")

                in_prog = None
                if len(busy):
                    b = busy.iloc[0]
                    in_prog = {"pred_duration": b.pred_duration, "elapsed": t - b.start_time}
                queue = [{"pred_duration": a.pred_duration} for a in ahead.itertuples()]
                queue.append({"pred_duration": p.pred_duration})

                lo, mid, hi = est.estimate(t, queue, in_prog)[-1]
                n_ahead = len(ahead) + len(busy)
                rows.append({"actual": p.wait_time, "lo": lo, "mid": mid, "hi": hi,
                             "naive": n_ahead * AVG_CONSULT, "n_ahead": n_ahead})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    sigma = calibrate_sigma()
    print(f"Measured duration spread (sigma): {sigma:.2f}")
    r = evaluate(sigma)
    w = r[r.n_ahead > 0]  # only patients who actually had someone ahead of them
    print(f"\n{len(r)} patients, {len(w)} of them had a queue ahead\n")
    print(f"Average error, our estimator   : {np.mean(np.abs(w.actual - w.mid)):.1f} min")
    print(f"Average error, 'people x 9 min': {np.mean(np.abs(w.actual - w.naive)):.1f} min")
    print(f"Actual wait inside our range   : {np.mean((w.actual >= w.lo) & (w.actual <= w.hi)):.0%}"
          f" (target about 80%)")
    print(f"Average range width            : {np.mean(w.hi - w.lo):.1f} min\n")
    print("Examples:")
    for x in w.head(6).itertuples():
        print(f"  shown to patient: {format_range(x.lo, x.hi):>10} | actual wait: {x.actual:.0f} min")