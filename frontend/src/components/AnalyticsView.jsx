import React from "react";
import WaitChart from "./WaitChart";

function CompareBar({ label, baseVal, optVal, unit = "m" }) {
  const max = Math.max(10, baseVal, optVal);
  const basePct = Math.round((baseVal / max) * 100);
  const optPct = Math.round((optVal / max) * 100);

  return (
    <div className="bar-row">
      <div className="bar-label-row">
        <span>{label}</span>
        <span className="muted">
          Baseline <strong>{baseVal.toFixed(1)}{unit}</strong> · Optimized{" "}
          <strong className="text-teal">{optVal.toFixed(1)}{unit}</strong>
        </span>
      </div>
      <div className="bar-tracks">
        <div className="bar-track">
          <div className="bar-fill bar-base" style={{ width: `${basePct}%` }} />
        </div>
        <div className="bar-track">
          <div className="bar-fill bar-opt" style={{ width: `${optPct}%` }} />
        </div>
      </div>
    </div>
  );
}

export default function AnalyticsView({ state, history }) {
  const base = state.clinics.baseline;
  const opt = state.clinics.optimized;
  const bm = base.metrics;
  const om = opt.metrics;

  const optWaiting = [
    ...opt.pool,
    ...opt.doctors.flatMap((d) => d.queue),
  ].sort((a, b) => b.waited - a.waited);

  return (
    <div className="analytics-stack">
      <div className="card">
        <WaitChart history={history} lunch={state.lunch} maxTime={state.max_time} />
      </div>

      <div className="analytics-split">
        <div className="card">
          <h3>Average Wait by Patient Type</h3>
          <p className="muted" style={{ marginBottom: 14 }}>
            Side-by-side comparison across appointments, walk-ins, and emergencies
          </p>
          <div className="bars-list">
            <CompareBar label="Booked Appointments" baseVal={bm.appointment_wait} optVal={om.appointment_wait} />
            <CompareBar label="Walk-in Patients" baseVal={bm.walk_in_wait} optVal={om.walk_in_wait} />
            <CompareBar label="Emergencies" baseVal={bm.emergency_wait} optVal={om.emergency_wait} />
            <CompareBar label="90th Percentile Wait" baseVal={bm.p90_wait} optVal={om.p90_wait} />
            <CompareBar label="Doctor Utilization" baseVal={bm.utilization_pct} optVal={om.utilization_pct} unit="%" />
          </div>
        </div>

        <div className="card">
          <h3>Doctor Workload ({state.clock})</h3>
          <p className="muted" style={{ marginBottom: 14 }}>
            Patients completed so far per doctor
          </p>
          <table className="clean-table">
            <thead>
              <tr>
                <th>Doctor</th>
                <th>Baseline Status</th>
                <th>Baseline Seen</th>
                <th>Optimized Status</th>
                <th>Optimized Seen</th>
              </tr>
            </thead>
            <tbody>
              {base.doctors.map((bd, idx) => {
                const od = opt.doctors[idx];
                return (
                  <tr key={bd.id}>
                    <td><strong>{bd.name}</strong></td>
                    <td>{bd.status.replace("_", " ")}</td>
                    <td>{bd.served_count}</td>
                    <td>{od.status.replace("_", " ")}</td>
                    <td className="text-teal"><strong>{od.served_count}</strong></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <div className="table-head">
          <div>
            <h3>Optimized Clinic Live Queue &amp; ML ETAs</h3>
            <p className="muted">Patients currently waiting, with 10th–90th percentile wait predictions</p>
          </div>
          <span className="muted">{optWaiting.length} waiting</span>
        </div>
        {optWaiting.length === 0 ? (
          <p className="muted" style={{ marginTop: 12 }}>No patients currently waiting in the optimized clinic.</p>
        ) : (
          <table className="clean-table" style={{ marginTop: 12 }}>
            <thead>
              <tr>
                <th>Patient</th>
                <th>Type</th>
                <th>Visit</th>
                <th>Age</th>
                <th>Waited</th>
                <th>Predicted ETA</th>
              </tr>
            </thead>
            <tbody>
              {optWaiting.slice(0, 15).map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.label}</strong></td>
                  <td>{p.type === "walk_in" ? "Walk-in" : p.type === "appointment" ? "Booked" : "Emergency"}</td>
                  <td>{p.visit.replace("_", "-")}</td>
                  <td>{p.age}</td>
                  <td>{p.waited.toFixed(0)} min</td>
                  <td><span className="eta-tag">{p.eta || "—"}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
