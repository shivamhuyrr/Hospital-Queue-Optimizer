"""tests/test_live_equivalence.py
The live engine must make exactly the same decisions as the batch simulator.
Run from the project root:  python -m pytest tests -q    (or: python tests/test_live_equivalence.py)
"""
import os, sys
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
for sub in ("simulator", "scheduler", "api"):
    sys.path.insert(0, os.path.join(ROOT, sub))
from generate_day import generate_day
from clinic_sim import run_policy
from live_clinic import LiveClinic


def check(seed, policy, outages):
    day = generate_day(seed)
    day["pred_duration"] = day["duration"] * 0.9          # stand-in predictions
    batch = run_policy(day, policy, outages)
    live = LiveClinic(day, policy, outages)
    live.tick_to(float("inf"))
    np.testing.assert_allclose(np.nan_to_num(batch["start_time"].to_numpy(), nan=-1),
                               np.nan_to_num(np.array(live.start), nan=-1), atol=1e-9)


def test_baseline_matches():
    for seed in range(5):
        check(seed, "baseline", [])


def test_optimized_matches():
    for seed in range(5):
        check(seed, "optimized", [])


def test_outages_match():
    for seed in range(5):
        for policy in ("baseline", "optimized"):
            check(seed, policy, [(1, 120, 210)])


def test_stepping_in_small_ticks_gives_same_result():
    day = generate_day(3)
    day["pred_duration"] = day["duration"] * 0.9
    stepped = LiveClinic(day, "optimized")
    for t in range(0, 600, 5):
        stepped.tick_to(t)
    whole = LiveClinic(day, "optimized")
    whole.tick_to(float("inf"))
    np.testing.assert_allclose(np.nan_to_num(np.array(stepped.start), nan=-1),
                               np.nan_to_num(np.array(whole.start), nan=-1), atol=1e-9)


if __name__ == "__main__":
    test_baseline_matches(); test_optimized_matches()
    test_outages_match(); test_stepping_in_small_ticks_gives_same_result()
    print("all live-engine equivalence tests passed")