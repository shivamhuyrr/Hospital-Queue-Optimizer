"""api/live_clinic.py
A clinic you can step through in time, poke with events, and ask "what will happen next?".

Same dispatch rules as scheduler/clinic_sim.py (a test checks they agree exactly), but incremental:
  tick_to(t)        move the clock forward
  add_patient(...)  inject a walk-in or emergency at the current time
  set_away(d, m)    doctor d is unavailable for m minutes starting now (re-planning kicks in)
  forecast()        Monte Carlo ETA ranges for everyone waiting, WITHOUT peeking at real durations
  snapshot()        everything the UI needs
"""
import os, sys, copy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("simulator", "scheduler", "models"):
    sys.path.insert(0, os.path.join(HERE, "..", sub))
import clinic_sim as cs
from generate_day import N_DOCTORS, LUNCH
from wait_estimator import format_range

NAN = float("nan")


class LiveClinic:
    def __init__(self, day, policy, outages=()):
        self.smart = policy == "optimized"
        d = day.reset_index(drop=True)
        n = len(d)
        self.pid = d["patient_id"].astype(int).tolist() if "patient_id" in d else list(range(n))
        self.ptype = d["patient_type"].tolist()
        self.visit = d["visit_type"].tolist()
        self.age = d["age"].astype(int).tolist()
        self.arr = d["arrival_time"].astype(float).tolist()
        self.sched = d["scheduled_time"].astype(float).tolist()          # NaN unless booked
        self.dur = d["duration"].astype(float).tolist()                  # real length: hidden from the UI
        self.pred = d["pred_duration"].astype(float).tolist() if "pred_duration" in d else [0.0] * n
        self.p_ns = d["p_no_show"].astype(float).tolist() if "p_no_show" in d else [0.0] * n
        self.booked = d["doctor_id"].fillna(-1).astype(int).tolist()
        self.no_show = d["no_show"].astype(bool).tolist()
        self.start, self.served = [NAN] * n, [-1] * n
        self.free_at = [0.0] * N_DOCTORS
        self.waiting, self.pin = [], {}
        self.outages = list(outages)
        self.now = 0.0
        self.pending = sorted((i for i in range(n) if not self.no_show[i]), key=lambda i: self.arr[i])

    # ---------- dispatch rules (mirror clinic_sim.run_policy) ----------
    def _in_out(self, d, t):
        return cs.in_outage(d, t, self.outages)

    def _key(self, i):
        bonus = cs.APPT_BONUS if self.smart and self.ptype[i] == "appointment" else 0.0
        w = cs.SPT_WEIGHT if self.smart else 0.0
        return (self.ptype[i] != "emergency", self.arr[i] - bonus + w * self.pred[i])

    def _ready(self, i, d):
        p = self.pin[i]
        if p is None or p == d:
            return self.arr[i]
        if not self.smart:
            return None
        return self.arr[i] if self._in_out(p, self.arr[i]) else self.arr[i] + cs.STEAL_AFTER

    def _candidate(self, d):
        r = {}
        for i in self.waiting:
            v = self._ready(i, d)
            if v is not None:
                r[i] = v
        if not r:
            return None
        s = cs.available_from(max(self.free_at[d], min(r.values())), d, self.outages)
        return s, min((i for i, v in r.items() if v <= s), key=self._key)

    def _advance(self, t):
        while True:
            best = None
            for d in range(N_DOCTORS):
                c = self._candidate(d)
                if c and (best is None or c[0] < best[0]):
                    best = (c[0], c[1], d)
            if best is None or best[0] > t:
                return
            s, i, d = best
            self.waiting.remove(i)
            self.start[i], self.served[i] = s, d
            self.free_at[d] = s + self.dur[i]

    def _arrive(self, i):
        t = self.arr[i]
        self._advance(t)
        if self.ptype[i] == "appointment":
            self.pin[i] = self.booked[i]
        elif self.smart:
            self.pin[i] = None                                            # shared pool
        else:
            docs = [d for d in range(N_DOCTORS) if not self._in_out(d, t)] or list(range(N_DOCTORS))
            self.pin[i] = min(docs, key=lambda d: (sum(self.pin[j] == d for j in self.waiting)
                                                   + (self.free_at[d] > t), self.free_at[d]))
        self.waiting.append(i)

    # ---------- time and events ----------
    def tick_to(self, t):
        while self.pending and self.arr[self.pending[0]] <= t:
            self._arrive(self.pending.pop(0))
        self._advance(t)
        self.now = max(self.now, t)

    def add_patient(self, kind, visit, age, duration, pred):
        """Inject a walk-in or emergency arriving right now. Returns the new patient's index."""
        self.pid.append((max(self.pid) + 1) if self.pid else 0)
        self.ptype.append(kind); self.visit.append(visit); self.age.append(int(age))
        self.arr.append(self.now); self.sched.append(NAN); self.dur.append(float(duration))
        self.pred.append(float(pred)); self.p_ns.append(0.0); self.booked.append(-1)
        self.no_show.append(False); self.start.append(NAN); self.served.append(-1)
        i = len(self.ptype) - 1
        self._arrive(i)
        self._advance(self.now)
        return i

    def set_away(self, d, minutes):
        self.outages.append((d, self.now, self.now + minutes))
        self._advance(self.now)

    # ---------- forecasting (uses predictions only, never real durations) ----------
    def fork(self):
        c = copy.copy(self)
        for name in ("arr", "dur", "start", "served", "free_at", "waiting", "outages", "pending"):
            setattr(c, name, list(getattr(self, name)))
        c.pin = dict(self.pin)
        return c

    def forecast(self, n_samples=20, sigma=0.34, seed=0):
        """{patient: (p10, p50, p90)} minutes until each waiting patient starts."""
        targets = list(self.waiting)
        if not targets:
            return {}
        rng, now, n = np.random.default_rng(seed), self.now, len(self.start)
        future = [i for i in range(n) if self.ptype[i] == "appointment" and self.arr[i] > now]
        waits = {i: [] for i in targets}
        for _ in range(n_samples):
            c = self.fork()
            for i in range(n):
                s = self.start[i]
                f = self.pred[i] * np.exp(sigma * rng.standard_normal() - sigma ** 2 / 2)
                if s == s and s <= now:
                    if now < s + self.dur[i]:                              # in progress: guess the remainder
                        c.dur[i] = (now - s) + max(f - (now - s), 1.0)
                        c.free_at[self.served[i]] = s + c.dur[i]
                elif s != s:
                    c.dur[i] = f
            c.pending = []                                               # unknown walk-ins are ignored,
            for i in future:                                             # booked patients may or may not show
                if rng.random() >= self.p_ns[i]:
                    c.arr[i] = max(self.sched[i], now)
                    c.pending.append(i)
            c.pending.sort(key=lambda i: c.arr[i])
            c.tick_to(float("inf"))
            for i in targets:
                waits[i].append(c.start[i] - now)
        return {i: tuple(np.percentile(w, [10, 50, 90])) for i, w in waits.items()}

    # ---------- what the UI sees ----------
    @staticmethod
    def _merged_outage_minutes(intervals, limit):
        clipped = sorted((max(0.0, a), min(limit, b)) for a, b in intervals if a < limit and b > 0)
        total, cur_a, cur_b = 0.0, None, None
        for a, b in clipped:
            if cur_a is None:
                cur_a, cur_b = a, b
            elif a <= cur_b:
                cur_b = max(cur_b, b)
            else:
                total += cur_b - cur_a
                cur_a, cur_b = a, b
        if cur_a is not None:
            total += cur_b - cur_a
        return total

    def metrics(self):
        now, waits, done, busy = self.now, [], 0, 0
        by_type = {"appointment": [], "walk_in": [], "emergency": []}
        for i, s in enumerate(self.start):
            if s == s and s <= now:
                w = s - self.arr[i]
                waits.append(w)
                if self.ptype[i] in by_type:
                    by_type[self.ptype[i]].append(w)
                if s + self.dur[i] <= now:
                    done += 1
                else:
                    busy += 1
        current = []
        for i in self.waiting:
            w = now - self.arr[i]
            current.append(w)
            if self.ptype[i] in by_type:
                by_type[self.ptype[i]].append(w)
        allw = waits + current

        utils = []
        if now > 0:
            lunch_elapsed = max(0.0, min(now, LUNCH[1]) - LUNCH[0])
            for d in range(N_DOCTORS):
                away_d = self._merged_outage_minutes(
                    [(a, b) for od, a, b in self.outages if od == d], now
                )
                open_d = max(0.0, now - lunch_elapsed - away_d)
                busy_d = sum(
                    max(0.0, min(self.start[i] + self.dur[i], now) - self.start[i])
                    for i in range(len(self.start))
                    if self.served[i] == d and self.start[i] == self.start[i] and self.start[i] < now
                )
                utils.append(min(1.0, busy_d / open_d) if open_d > 0 else 0.0)

        no_shows = sum(1 for x in self.no_show if x)
        return {
            "seen": done,
            "in_consult": busy,
            "waiting": len(self.waiting),
            "upcoming": len(self.pending),
            "no_shows": no_shows,
            "total_patients": len(self.start) - no_shows,
            "avg_wait": round(float(np.mean(allw)), 1) if allw else 0.0,
            "p90_wait": round(float(np.percentile(allw, 90)), 1) if allw else 0.0,
            "max_wait": round(float(max(allw)), 1) if allw else 0.0,
            "appointment_wait": round(float(np.mean(by_type["appointment"])), 1) if by_type["appointment"] else 0.0,
            "walk_in_wait": round(float(np.mean(by_type["walk_in"])), 1) if by_type["walk_in"] else 0.0,
            "emergency_wait": round(float(np.mean(by_type["emergency"])), 1) if by_type["emergency"] else 0.0,
            "utilization_pct": round(float(np.mean(utils)) * 100, 1) if utils else 0.0,
        }

    def snapshot(self, eta=None):
        now, eta = self.now, eta or {}

        def pat(i):
            e = eta.get(i)
            return {"id": self.pid[i], "label": f"P{self.pid[i] + 1:03d}", "type": self.ptype[i], "visit": self.visit[i],
                    "age": self.age[i], "waited": round(now - self.arr[i], 1), "doctor": self.pin.get(i),
                    "scheduled": round(self.sched[i], 1) if self.sched[i] == self.sched[i] else None,
                    "eta": format_range(e[0], e[2]) if e else None,
                    "eta_mid": round(float(e[1]), 1) if e else None}

        order = sorted(self.waiting, key=self._key)
        doctors = []
        for d in range(N_DOCTORS):
            cur = next((i for i in range(len(self.start))
                        if self.served[i] == d and self.start[i] <= now < self.start[i] + self.dur[i]), None)
            active_outages = [b for od, a, b in self.outages if od == d and a <= now < b]
            away_remaining = round(max(active_outages) - now, 1) if active_outages else 0.0
            if active_outages:
                status = "away"
            elif cur is not None:
                status = "in_consult"
            else:
                status = "lunch" if LUNCH[0] <= now < LUNCH[1] else "free"
            current = None
            if cur is not None:
                current = pat(cur)
                current["elapsed"] = round(now - self.start[cur], 1)
                current["expected_total"] = round(self.pred[cur], 1) if self.pred[cur] else None
            served_count = sum(
                1 for i, s in enumerate(self.start)
                if self.served[i] == d and s == s and s + self.dur[i] <= now
            )
            doctors.append({
                "id": d,
                "name": f"Dr. {chr(65 + d)}",
                "status": status,
                "away_remaining": away_remaining,
                "served_count": served_count,
                "current": current,
                "queue": [pat(i) for i in order if self.pin[i] == d],
            })
        return {"doctors": doctors, "pool": [pat(i) for i in order if self.pin[i] is None],
                "metrics": self.metrics()}