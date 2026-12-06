"""simulator/baseline.py
Baseline clinic ("no system") with the agreed rules:
- appointments go to their booked doctor, first come first served
- walk-ins and emergencies pick the doctor with the shortest visible line
- emergencies jump to the front of the waiting queue (never interrupt a consult)
- no-shows leave an empty gap, nobody fills it
- doctors start no consult during lunch (240-300)
"""
import numpy as np
import pandas as pd
from generate_day import generate_day, N_DOCTORS, LUNCH, DAY_END


def after_lunch(t):
    """Push a start time out of the lunch break."""
    return LUNCH[1] if LUNCH[0] <= t < LUNCH[1] else t


def simulate_baseline(day):
    df = day.copy()
    df["start_time"] = np.nan
    df["end_time"] = np.nan
    df["wait_time"] = np.nan

    free_at = [0.0] * N_DOCTORS
    queues = [[] for _ in range(N_DOCTORS)]  # lists of row indices waiting

    def pick_next(d):
        """Emergencies first, then earliest arrival."""
        return min(queues[d], key=lambda i: (df.at[i, "patient_type"] != "emergency",
                                             df.at[i, "arrival_time"]))

    def advance(t):
        """Start every consult that can begin at or before time t."""
        for d in range(N_DOCTORS):
            while queues[d]:
                i = pick_next(d)
                start = after_lunch(max(free_at[d], df.at[i, "arrival_time"]))
                if start > t:
                    break
                queues[d].remove(i)
                df.at[i, "start_time"] = start
                df.at[i, "end_time"] = start + df.at[i, "duration"]
                df.at[i, "wait_time"] = start - df.at[i, "arrival_time"]
                free_at[d] = df.at[i, "end_time"]

    def shortest_line(t):
        """Visible line = people waiting + the one being seen."""
        return min(range(N_DOCTORS),
                   key=lambda d: (len(queues[d]) + (free_at[d] > t), free_at[d]))

    for i in df.index[~df["no_show"]]:
        t = df.at[i, "arrival_time"]
        advance(t)
        if pd.isna(df.at[i, "doctor_id"]):
            df.at[i, "doctor_id"] = shortest_line(t)
        queues[int(df.at[i, "doctor_id"])].append(i)

    advance(float("inf"))
    return df


def summarize(df):
    """Key metrics for one simulated day."""
    seen = df[~df["no_show"]]
    waits = seen["wait_time"]
    routine = seen[seen["patient_type"] != "emergency"]["wait_time"]

    idle, util = 0.0, []
    for d, g in seen.groupby("doctor_id"):
        finish = max(DAY_END, g["end_time"].max())
        open_time = finish - (LUNCH[1] - LUNCH[0])
        busy = g["duration"].sum()
        idle += open_time - busy
        util.append(busy / open_time)

    return {
        "avg_wait": waits.mean(),
        "p90_wait": waits.quantile(0.9),
        "max_wait": waits.max(),
        "avg_wait_routine": routine.mean(),
        "emergency_wait": seen[seen["patient_type"] == "emergency"]["wait_time"].mean(),
        "doctor_idle_min": idle,
        "utilization": float(np.mean(util)),
    }


def run_many(n_days=100, seed=0):
    rows = [summarize(simulate_baseline(generate_day(seed + k))) for k in range(n_days)]
    return pd.DataFrame(rows)


if __name__ == "__main__":
    one = simulate_baseline(generate_day(seed=42))
    print(one.round(1).head(12).to_string())
    print("\nOne day:", {k: round(v, 1) for k, v in summarize(one).items()})
    res = run_many(100)
    print("\nAverage over 100 days:\n", res.mean().round(2))
    res.to_csv("baseline_results.csv", index=False)