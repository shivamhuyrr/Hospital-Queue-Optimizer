"""tests/test_models_and_booking.py
Unit tests for wait-time estimator and OR-Tools slot booking.
"""
import os
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
for sub in ("simulator", "models", "scheduler"):
    sys.path.insert(0, os.path.join(ROOT, sub))

from generate_day import generate_day, make_slots
from wait_estimator import WaitEstimator, format_range, predict_durations
import slot_booking as sb


def test_format_range_and_wait_estimator():
    assert format_range(1.2, 4.1) == "under 5 min"
    assert format_range(12.3, 18.7) == "10-20 min"

    est = WaitEstimator(sigma=0.34, n_samples=200, seed=123)
    queue = [
        {"pred_duration": 8.0, "p_no_show": 0.1},
        {"pred_duration": 12.0, "p_no_show": 0.0},
    ]
    out = est.estimate(now=60.0, queue=queue, in_progress={"pred_duration": 10.0, "elapsed": 4.0})
    assert out.shape == (2, 3)
    for lo, mid, hi in out:
        assert 0.0 <= lo <= mid <= hi


def test_even_booking_and_rebook_preserve_patients():
    day = generate_day(42)
    n_app = int((day["patient_type"] == "appointment").sum())
    slots = sb.even_booking(n_app)
    assert len(slots) == n_app
    valid_slots = set(make_slots())
    assert all(s in valid_slots for s in slots)

    rebooked = sb.rebook(day, slots)
    assert len(rebooked) == len(day)
    assert int(rebooked["no_show"].sum()) == int(day["no_show"].sum())
    preds = predict_durations(sb.dur_model, rebooked)
    assert np.all(preds > 0)


def test_cpsat_solve_booking_assigns_unique_even_slots():
    day = generate_day(42)
    n_app = int((day["patient_type"] == "appointment").sum())
    even = sb.even_booking(n_app)
    loads = sb.expected_loads(day)
    assigned = sb.solve_booking(loads, slots=even, time_limit=8.0, seed=42)
    assert len(assigned) == n_app
    assert set(assigned) == set(even)
