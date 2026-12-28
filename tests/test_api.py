"""tests/test_api.py
End-to-end tests for the FastAPI backend (api/main.py).
Run from the project root:  python -m pytest tests -v
"""
import os
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

import api.main as api_main


@pytest.fixture(autouse=True)
def reset_session():
    api_main.SESSION = None
    yield
    api_main.SESSION = None


client = TestClient(api_main.app)


def test_state_requires_session():
    res = client.get("/api/state")
    assert res.status_code == 409


def test_health_endpoint():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "session_active": False}
    client.post("/api/start", json={"seed": 1, "booking": "even"})
    assert client.get("/api/health").json()["session_active"] is True


def test_request_validation():
    assert client.post("/api/start", json={"seed": -1, "booking": "even"}).status_code == 422
    assert client.post("/api/start", json={"seed": 1, "booking": "unknown"}).status_code == 422
    client.post("/api/start", json={"seed": 1, "booking": "even"})
    assert client.post("/api/tick", json={"minutes": -5}).status_code == 422
    assert client.post("/api/tick", json={"minutes": 121}).status_code == 422


def test_start_tick_and_finish_lifecycle():
    res = client.post("/api/start", json={"seed": 42, "booking": "even"})
    assert res.status_code == 200
    body = res.json()
    assert body["seed"] == 42
    assert body["booking"] == "even"
    assert body["clock"] == "09:00"
    assert set(body["clinics"].keys()) == {"baseline", "optimized"}
    assert len(body["clinics"]["baseline"]["doctors"]) == 3
    assert len(body["clinics"]["optimized"]["doctors"]) == 3

    # Step forward to mid-morning when queues exist
    for _ in range(12):
        res = client.post("/api/tick", json={"minutes": 10})
        assert res.status_code == 200
    mid = res.json()
    assert mid["now"] == 120.0
    assert mid["clock"] == "11:00"

    # Baseline never emits ETAs; optimized emits ETA strings for waiting patients
    base_waiting = [
        p for d in mid["clinics"]["baseline"]["doctors"] for p in d["queue"]
    ] + mid["clinics"]["baseline"]["pool"]
    opt_waiting = [
        p for d in mid["clinics"]["optimized"]["doctors"] for p in d["queue"]
    ] + mid["clinics"]["optimized"]["pool"]
    assert all(p["eta"] is None for p in base_waiting)
    assert all(p["eta"] is not None for p in opt_waiting)

    # Finish day clears all queues
    end = client.post("/api/finish").json()
    assert end["now"] == api_main.MAX_TIME
    for name in ("baseline", "optimized"):
        m = end["clinics"][name]["metrics"]
        assert m["waiting"] == 0
        assert m["in_consult"] == 0
        assert m["seen"] == m["total_patients"]


def test_disruptions_affect_both_clinics_and_validate_inputs():
    start = client.post("/api/start", json={"seed": 11, "booking": "even"}).json()
    base_total = start["clinics"]["baseline"]["metrics"]["total_patients"]
    opt_total = start["clinics"]["optimized"]["metrics"]["total_patients"]
    assert base_total == opt_total

    client.post("/api/tick", json={"minutes": 60})
    em = client.post("/api/emergency").json()
    wi = client.post("/api/walkin").json()
    assert wi["clinics"]["baseline"]["metrics"]["total_patients"] == base_total + 2
    assert wi["clinics"]["optimized"]["metrics"]["total_patients"] == opt_total + 2
    assert any("EMERGENCY" in ev["text"] for ev in em["events"])
    assert any("Walk-in" in ev["text"] for ev in wi["events"])

    away = client.post("/api/doctor_away", json={"doctor": 1, "minutes": 45}).json()
    assert away["clinics"]["baseline"]["doctors"][1]["status"] == "away"
    assert away["clinics"]["baseline"]["doctors"][1]["away_remaining"] == 45.0
    assert away["clinics"]["optimized"]["doctors"][1]["status"] == "away"

    bad_doc = client.post("/api/doctor_away", json={"doctor": 9, "minutes": 30})
    assert bad_doc.status_code == 400
    bad_min = client.post("/api/doctor_away", json={"doctor": 0, "minutes": -5})
    assert bad_min.status_code == 400


def test_start_with_cpsat_solver_booking():
    res = client.post("/api/start", json={"seed": 7, "booking": "solver"})
    assert res.status_code == 200
    body = res.json()
    assert body["booking"] == "solver"
    assert body["clinics"]["optimized"]["metrics"]["total_patients"] == body["clinics"]["baseline"]["metrics"]["total_patients"]


def test_serves_built_frontend_index():
    if os.path.isdir(api_main.FRONTEND_DIST):
        res = client.get("/")
        assert res.status_code == 200
        assert "Hospital Queue & Appointment Optimizer" in res.text


def test_patient_labels_match_across_clinics():
    client.post("/api/start", json={"seed": 42, "booking": "even"})
    mid = client.post("/api/tick", json={"minutes": 120}).json()

    def collect(clinic):
        pats = []
        for d in clinic["doctors"]:
            if d["current"]:
                pats.append(d["current"])
            pats.extend(d["queue"])
        pats.extend(clinic["pool"])
        return {p["label"]: (p["type"], p["visit"], p["age"]) for p in pats}

    base_map = collect(mid["clinics"]["baseline"])
    opt_map = collect(mid["clinics"]["optimized"])
    shared = set(base_map) & set(opt_map)
    assert len(shared) > 0
    for label in shared:
        assert base_map[label] == opt_map[label]
