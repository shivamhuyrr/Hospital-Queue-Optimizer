import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertOctagon,
  Clock,
  FastForward,
  Pause,
  Play,
  RotateCcw,
  StepForward,
  UserPlus,
  UserX,
} from "lucide-react";
import * as api from "./api";
import ClinicPanel from "./components/ClinicPanel";
import WaitChart from "./components/WaitChart";
import AnalyticsView from "./components/AnalyticsView";
import GuideView from "./components/GuideView";

function makePoint(state) {
  const b = state.clinics.baseline.metrics;
  const o = state.clinics.optimized.metrics;
  return {
    now: state.now,
    baseAvg: b.avg_wait,
    optAvg: o.avg_wait,
  };
}

function CompareKpi({ label, baseVal, optVal, unit = "m" }) {
  const diff = optVal - baseVal;
  const pct = baseVal > 0 ? Math.round((Math.abs(diff) / baseVal) * 100) : 0;
  const good = diff <= 0;
  const empty = baseVal === 0 && optVal === 0;
  const badgeText = empty ? "No data" : diff === 0 ? "No change" : `${good ? "↓" : "↑"} ${pct}%`;

  return (
    <div className="kpi-card">
      <div className="kpi-top">
        <span className="kpi-label">{label}</span>
        <span className={`delta-badge ${empty ? "badge-muted" : good ? "badge-good" : "badge-warn"}`}>
          {badgeText}
        </span>
      </div>
      <div className="kpi-compare">
        <div className="kpi-metric">
          <span className="kpi-tag tag-amber">Baseline</span>
          <strong className="kpi-num">{baseVal.toFixed(1)}<small>{unit}</small></strong>
        </div>
        <span className="kpi-arrow">→</span>
        <div className="kpi-metric">
          <span className="kpi-tag tag-teal">Optimized</span>
          <strong className="kpi-num text-teal">{optVal.toFixed(1)}<small>{unit}</small></strong>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState("live");
  const [state, setState] = useState(null);
  const [history, setHistory] = useState([]);
  const [seedInput, setSeedInput] = useState("42");
  const [booking, setBooking] = useState("even");
  const [awayDoc, setAwayDoc] = useState(1);
  const [awayMin, setAwayMin] = useState(60);
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const busyRef = useRef(false);

  const pushPoints = (next, resetHistory = false) => {
    setState(next);
    const pt = makePoint(next);
    setHistory((prev) => {
      if (resetHistory) return [pt];
      if (prev.length > 0 && prev[prev.length - 1].now === pt.now) {
        return [...prev.slice(0, -1), pt];
      }
      return [...prev, pt];
    });
    if (next.now >= next.max_time) setPlaying(false);
  };

  const runAction = async (fn, { resetHistory = false, isStart = false } = {}) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    if (isStart) setStarting(true);
    setError("");
    try {
      const next = await fn();
      pushPoints(next, resetHistory);
    } catch (err) {
      setError(err.message || "Action failed");
      setPlaying(false);
    } finally {
      busyRef.current = false;
      setBusy(false);
      setStarting(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const s = await api.getState();
        if (!cancelled) {
          setSeedInput(String(s.seed));
          setBooking(s.booking || "even");
          pushPoints(s, true);
        }
      } catch (err) {
        if (err.status === 409 && !cancelled) {
          const s = await api.startSession({ seed: 42, booking: "even" });
          if (!cancelled) {
            setSeedInput(String(s.seed));
            pushPoints(s, true);
          }
        } else if (!cancelled) {
          setError(err.message || "Cannot connect to backend API");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      runAction(() => api.tickMinutes(5));
    }, 850);
    return () => clearInterval(id);
  }, [playing]);

  const parsedSeed = () => {
    const n = Number(seedInput);
    return seedInput.trim() !== "" && Number.isFinite(n) ? Math.trunc(n) : 42;
  };

  const handleReset = (e) => {
    e?.preventDefault();
    setPlaying(false);
    runAction(
      async () => {
        const s = await api.startSession({ seed: parsedSeed(), booking });
        setSeedInput(String(s.seed));
        return s;
      },
      { resetHistory: true, isStart: true }
    );
  };

  const runDoctorOutageDemo = () => {
    setPlaying(false);
    setTab("live");
    runAction(
      async () => {
        let s = await api.startSession({ seed: parsedSeed(), booking });
        const pts = [makePoint(s)];
        for (let i = 0; i < 4; i++) {
          s = await api.tickMinutes(30);
          pts.push(makePoint(s));
        }
        s = await api.setDoctorAway(1, 90);
        pts[pts.length - 1] = makePoint(s);
        s = await api.tickMinutes(45);
        pts.push(makePoint(s));
        setHistory(pts);
        setState(s);
        return s;
      },
      { resetHistory: false, isStart: true }
    );
  };

  const runFullDayDemo = () => {
    setPlaying(false);
    runAction(
      async () => {
        let s = await api.startSession({ seed: parsedSeed(), booking });
        const pts = [makePoint(s)];
        for (let t = 0; t < 10; t++) {
          s = await api.tickMinutes(60);
          pts.push(makePoint(s));
        }
        setHistory(pts);
        setState(s);
        return s;
      },
      { resetHistory: false, isStart: true }
    );
  };

  if (!state) {
    return (
      <div className="loading-shell">
        <div className="loading-card">
          <div className="brand-icon loading-icon"><Activity size={20} /></div>
          <h2>Hospital Queue Optimizer</h2>
          {error ? <p className="error-banner">{error}</p> : (
            <p className="muted loading-text">
              <span className="spinner" aria-hidden="true" />
              Loading clinic simulation…
            </p>
          )}
        </div>
      </div>
    );
  }

  const baseM = state.clinics.baseline.metrics;
  const optM = state.clinics.optimized.metrics;
  const progressPct = Math.min(100, Math.round((state.now / state.max_time) * 100));
  const atEnd = state.now >= state.max_time;

  return (
    <div className="app-root">
      {/* Top Navigation */}
      <nav className="navbar">
        <div className="nav-brand">
          <div className="brand-icon"><Activity size={18} /></div>
          <div className="brand-copy">
            <span className="brand-title">Hospital Queue Optimizer</span>
            <span className="brand-sub">Clinic Operations Lab</span>
          </div>
        </div>

        <div className="nav-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "live"}
            className={`nav-tab ${tab === "live" ? "nav-tab-active" : ""}`}
            onClick={() => setTab("live")}
          >
            Live Clinic
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "analytics"}
            className={`nav-tab ${tab === "analytics" ? "nav-tab-active" : ""}`}
            onClick={() => setTab("analytics")}
          >
            Analytics
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "guide"}
            className={`nav-tab ${tab === "guide" ? "nav-tab-active" : ""}`}
            onClick={() => setTab("guide")}
          >
            How It Works
          </button>
        </div>

        <div className="nav-actions">
          <span className="nav-clock" title="Current simulation clock">
            <span className="clock-dot" aria-hidden="true" />
            <Clock size={14} /> {state.clock}
          </span>
          <button
            type="button"
            className={`btn ${playing ? "btn-amber" : "btn-teal"}`}
            disabled={atEnd}
            onClick={() => setPlaying((p) => !p)}
          >
            {playing ? <Pause size={14} /> : <Play size={14} />}
            {playing ? "Pause" : "Play"}
          </button>
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={handleReset}>
            <RotateCcw size={14} /> {starting && booking === "solver" ? "Solving…" : "Reset"}
          </button>
        </div>
      </nav>

      {/* Full-Width Workspace */}
      <div className="workspace">
        {/* Left Control Sidebar */}
        <aside className="sidebar">
          <div className="side-section clock-section">
            <div className="side-title">
              <span>Clinic Clock</span>
              <span className={`status-pill ${state.now >= state.lunch[0] && state.now < state.lunch[1] ? "status-lunch" : state.now >= state.day_end ? "status-away" : "status-free"}`}>
                {state.now >= state.lunch[0] && state.now < state.lunch[1]
                  ? "Lunch"
                  : state.now >= state.day_end
                    ? "Overtime"
                    : "Open"}
              </span>
            </div>
            <div className="big-clock">{state.clock}</div>
            <div className="timeline-bar" title="09:00 to 19:00 (amber = 13:00–14:00 lunch)">
              <div
                className="timeline-lunch"
                style={{
                  left: `${(state.lunch[0] / state.max_time) * 100}%`,
                  width: `${((state.lunch[1] - state.lunch[0]) / state.max_time) * 100}%`,
                }}
              />
              <div className="timeline-fill" style={{ width: `${progressPct}%` }} />
            </div>
            <div className="side-btn-row">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy || atEnd}
                onClick={() => runAction(() => api.tickMinutes(15))}
              >
                <StepForward size={14} /> +15m
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy || atEnd}
                onClick={() => runAction(() => api.tickMinutes(30))}
              >
                +30m
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy || atEnd}
                onClick={() => {
                  setPlaying(false);
                  runAction(() => api.finishDay());
                }}
              >
                <FastForward size={14} /> End
              </button>
            </div>
          </div>

          <div className="side-section">
            <div className="side-title">Quick Demos</div>
            <button type="button" className="btn btn-teal btn-full" disabled={busy} onClick={runDoctorOutageDemo}>
              Doctor Outage Demo
            </button>
            <button type="button" className="btn btn-secondary btn-full" disabled={busy} onClick={runFullDayDemo}>
              Full Day Demo
            </button>
          </div>

          <div className="side-section">
            <div className="side-title">Trigger Disruptions</div>
            <div className="side-btn-row">
              <button type="button" className="btn btn-danger" disabled={busy} onClick={() => runAction(() => api.triggerEmergency())}>
                <AlertOctagon size={14} /> Emergency
              </button>
              <button type="button" className="btn btn-sky" disabled={busy} onClick={() => runAction(() => api.addWalkIn())}>
                <UserPlus size={14} /> Walk-in
              </button>
            </div>
            <div className="away-box">
              <select value={awayDoc} onChange={(e) => setAwayDoc(Number(e.target.value))} aria-label="Doctor">
                <option value={0}>Dr. A</option>
                <option value={1}>Dr. B</option>
                <option value={2}>Dr. C</option>
              </select>
              <select value={awayMin} onChange={(e) => setAwayMin(Number(e.target.value))} aria-label="Outage duration">
                <option value={30}>30m</option>
                <option value={60}>60m</option>
                <option value={90}>90m</option>
              </select>
              <button
                type="button"
                className="btn btn-amber-outline"
                disabled={busy}
                onClick={() => runAction(() => api.setDoctorAway(awayDoc, awayMin))}
              >
                <UserX size={14} /> Away
              </button>
            </div>
          </div>

          <form className="side-section" onSubmit={handleReset}>
            <div className="side-title">Simulation Setup</div>
            <label className="side-field">
              <span>Day Seed</span>
              <input type="number" value={seedInput} onChange={(e) => setSeedInput(e.target.value)} />
            </label>
            <label className="side-field">
              <span>Slot Mode</span>
              <select value={booking} onChange={(e) => setBooking(e.target.value)}>
                <option value="even">Even Spread</option>
                <option value="solver">OR-Tools AI</option>
              </select>
            </label>
            <button type="submit" className="btn btn-secondary btn-full" disabled={busy}>
              Apply &amp; Restart
            </button>
          </form>

          <div className="side-section side-events">
            <div className="side-title">Activity Log</div>
            <ul className="event-list">
              {[...state.events].reverse().map((ev, idx) => (
                <li key={`${ev.time}-${idx}`} className="event-item">
                  <span className="event-time">{ev.time}</span>
                  <span>{ev.text}</span>
                </li>
              ))}
            </ul>
          </div>
        </aside>

        {/* Main Content Area (uses remaining screen width) */}
        <main className="main-area">
          {error && <div className="error-banner">{error}</div>}

          {tab === "live" && (
            <>
              <section className="kpi-row">
                <CompareKpi label="Average Wait" baseVal={baseM.avg_wait} optVal={optM.avg_wait} />
                <CompareKpi label="Worst (Max) Wait" baseVal={baseM.max_wait} optVal={optM.max_wait} />
                <div className="kpi-card">
                  <div className="kpi-top">
                    <span className="kpi-label">Waiting Now</span>
                    <span className="delta-badge badge-muted">
                      {optM.seen} / {optM.total_patients} served
                    </span>
                  </div>
                  <div className="kpi-compare">
                    <div className="kpi-metric">
                      <span className="kpi-tag tag-amber">Baseline</span>
                      <strong className="kpi-num">{baseM.waiting}<small>waiting</small></strong>
                    </div>
                    <span className="kpi-arrow">→</span>
                    <div className="kpi-metric">
                      <span className="kpi-tag tag-teal">Optimized</span>
                      <strong className="kpi-num text-teal">{optM.waiting}<small>waiting</small></strong>
                    </div>
                  </div>
                </div>
              </section>

              <section className="clinics-split">
                <ClinicPanel
                  kind="baseline"
                  title="Baseline Clinic"
                  subtitle="Random booking · Pinned walk-in lines"
                  data={state.clinics.baseline}
                />
                <ClinicPanel
                  kind="optimized"
                  title="Optimized Clinic"
                  subtitle="Smart booking · Shared pool · Live ETAs"
                  data={state.clinics.optimized}
                />
              </section>

              <section className="card">
                <WaitChart history={history} lunch={state.lunch} maxTime={state.max_time} />
              </section>
            </>
          )}

          {tab === "analytics" && <AnalyticsView state={state} history={history} />}

          {tab === "guide" && <GuideView onRunOutageDemo={runDoctorOutageDemo} />}

          <footer className="app-footer">
            <span>Synthetic clinic simulation · Baseline vs Optimized</span>
            <span>Same patients &amp; disruptions in both clinics</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
