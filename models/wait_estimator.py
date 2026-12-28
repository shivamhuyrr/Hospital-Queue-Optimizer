"""models/wait_estimator.py
Monte Carlo wait-time estimator for ONE doctor's queue.

Idea: replay the queue 400 times. Each replay draws random consultation lengths around the
model's prediction (and randomly drops booked patients who may not show). The spread of the
replays gives a range (10th-90th percentile) instead of a single fragile number.
"""
import numpy as np

LUNCH = (240, 300)
VISIT_CODE = {"new": 0, "follow_up": 1, "emergency": 2}
DUR_FEATURES = ["visit_code", "age", "complaints", "arrival_time"]


def after_lunch(t):
    """Vectorised: push start times that fall in lunch to the end of lunch."""
    return np.where((t >= LUNCH[0]) & (t < LUNCH[1]), LUNCH[1], t)


def predict_durations(model, df):
    """Predicted consultation minutes for each row.

    Accepts either a DataFrame with visit_type/age/complaints/arrival_time columns or a
    numeric 2D array already ordered as DUR_FEATURES (visit_code, age, complaints, arrival_time).
    """
    if isinstance(df, np.ndarray):
        X = df
    else:
        X = np.column_stack([
            df["visit_type"].map(VISIT_CODE).to_numpy(dtype=float),
            df["age"].to_numpy(dtype=float),
            df["complaints"].to_numpy(dtype=float),
            df["arrival_time"].to_numpy(dtype=float),
        ])
    return np.asarray(model.predict(X), dtype=float)


def format_range(lo, hi, step=5):
    """Turn raw minutes into a patient-friendly range, e.g. '25-35 min'."""
    lo_r = int(np.floor(lo / step) * step)
    hi_r = int(np.ceil(hi / step) * step)
    return "under 5 min" if hi_r <= step else f"{lo_r}-{hi_r} min"


class WaitEstimator:
    def __init__(self, sigma=0.4, n_samples=400, seed=0):
        self.sigma = sigma          # spread of real durations around the prediction
        self.n = n_samples
        self.rng = np.random.default_rng(seed)

    def _sample(self, pred):
        """n random durations whose average is `pred`."""
        z = self.rng.standard_normal(self.n)
        return pred * np.exp(self.sigma * z - self.sigma ** 2 / 2)

    def estimate(self, now, queue, in_progress=None):
        """
        now         current time (minutes since opening)
        queue       ordered list of dicts, one per patient, in the order they will be seen:
                    {"pred_duration": float,
                     "available_at": float   (optional; booked patients who haven't arrived yet),
                     "p_no_show": float      (optional; from the no-show model)}
        in_progress dict {"pred_duration", "elapsed"} for the consult happening now, or None

        Returns an array of shape (len(queue), 3): wait in minutes [p10, p50, p90] per patient.
        """
        free = np.full(self.n, float(now))
        if in_progress:
            remaining = self._sample(in_progress["pred_duration"]) - in_progress["elapsed"]
            free = now + np.maximum(remaining, 1.0)

        waits = []
        for item in queue:
            available = max(now, item.get("available_at", now))
            start = after_lunch(np.maximum(free, available))
            waits.append(start - now)
            shows = self.rng.random(self.n) >= item.get("p_no_show", 0.0)
            free = np.where(shows, start + self._sample(item["pred_duration"]), free)

        return np.array([np.percentile(w, [10, 50, 90]) for w in waits])