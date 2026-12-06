"""simulator/generate_day.py  (v2)
One synthetic clinic day. Times are minutes since opening (0 = 9:00, 480 = 17:00); lunch 240-300.
v2 adds patient features (age, complaints, lead_days, prev_no_shows, day_of_week) and makes
duration / no-show depend on them, so the ML models have real patterns to learn.
"""
import numpy as np
import pandas as pd

N_DOCTORS = 3
SLOT_MIN = 15
DAY_END = 480
LUNCH = (240, 300)
N_APPOINTMENTS = 65
N_WALKINS = 60
NEW_PATIENT_SHARE = 0.40
BASE_DURATION = {"new": 10.0, "follow_up": 5.8, "emergency": 17.0}
NOISE_CV = 0.35


def true_duration(rng, visit, age, complaints, t):
    """Hidden 'real world' rule the duration model must discover."""
    mean = BASE_DURATION[visit]
    mean *= 1 + 0.15 * (complaints - 1)      # more complaints, longer visit
    mean *= 1 + 0.008 * (age - 40)           # older patients take longer
    mean *= 1 + 0.0004 * t                   # doctors slow down late in the day
    sigma2 = np.log(1 + NOISE_CV ** 2)
    return rng.lognormal(np.log(mean) - sigma2 / 2, np.sqrt(sigma2))


def no_show_prob(lead_days, prev_no_shows, dow, age):
    """Hidden rule for the no-show model: long lead time and past no-shows raise risk."""
    logit = (-2.8 + 0.05 * lead_days + 0.7 * prev_no_shows
             + 0.25 * (dow in (0, 5)) - 0.01 * (age - 40))
    return 1 / (1 + np.exp(-logit))


def make_slots():
    times = [t for t in range(0, DAY_END, SLOT_MIN) if not (LUNCH[0] <= t < LUNCH[1])]
    return [(d, t) for d in range(N_DOCTORS) for t in times]


def generate_day(seed=None):
    rng = np.random.default_rng(seed)
    dow = int(rng.integers(0, 6))  # Mon=0 ... Sat=5
    rows = []

    def patient(kind, visit, arrival, doctor=None, slot=None):
        age = int(np.clip(rng.normal(40, 18), 1, 90))
        complaints = int(rng.choice([1, 2, 3], p=[0.6, 0.3, 0.1]))
        row = {
            "patient_type": kind, "visit_type": visit, "doctor_id": doctor,
            "scheduled_time": slot, "arrival_time": arrival, "age": age,
            "complaints": complaints, "day_of_week": dow,
            "lead_days": None, "prev_no_shows": None, "no_show": False,
            "duration": true_duration(rng, visit, age, complaints, arrival),
        }
        if kind == "appointment":
            row["lead_days"] = int(rng.integers(0, 31))
            row["prev_no_shows"] = int(rng.choice([0, 1, 2, 3], p=[0.6, 0.25, 0.1, 0.05]))
            p = no_show_prob(row["lead_days"], row["prev_no_shows"], dow, age)
            row["no_show"] = bool(rng.random() < p)
        return row

    # Appointments
    slots = make_slots()
    for i in rng.choice(len(slots), size=N_APPOINTMENTS, replace=False):
        doctor, slot = slots[i]
        visit = "new" if rng.random() < NEW_PATIENT_SHARE else "follow_up"
        rows.append(patient("appointment", visit, max(0, slot + rng.normal(-5, 6)), doctor, slot))

    # Walk-ins: 60% morning, 40% afternoon
    for _ in range(N_WALKINS):
        arrival = rng.uniform(0, LUNCH[0]) if rng.random() < 0.6 else rng.uniform(LUNCH[1], DAY_END - 30)
        visit = "new" if rng.random() < NEW_PATIENT_SHARE else "follow_up"
        rows.append(patient("walk_in", visit, arrival))

    # Emergencies
    for _ in range(rng.integers(1, 3)):
        rows.append(patient("emergency", "emergency", rng.uniform(0, DAY_END - 60)))

    df = pd.DataFrame(rows).sort_values("arrival_time").reset_index(drop=True)
    df.insert(0, "patient_id", df.index)
    return df


if __name__ == "__main__":
    day = generate_day(seed=42)
    print(day.round(1).head(10).to_string())
    print(day.groupby("visit_type")["duration"].mean().round(1))
    appts = day[day.patient_type == "appointment"]
    print("no-show rate:", round(appts.no_show.mean(), 2))