import React from "react";
import { Stethoscope, Users } from "lucide-react";

const STATUS_META = {
  free: { label: "Available", cls: "status-free" },
  in_consult: { label: "In consult", cls: "status-busy" },
  lunch: { label: "Lunch", cls: "status-lunch" },
  away: { label: "Away", cls: "status-away" },
};

const TYPE_LABEL = {
  emergency: "Emergency",
  appointment: "Booked",
  walk_in: "Walk-in",
};

function PatientChip({ patient, showEta }) {
  const dotCls =
    patient.type === "emergency"
      ? "dot-emergency"
      : patient.type === "appointment"
        ? "dot-appt"
        : "dot-walkin";

  return (
    <div className={`patient-chip ${patient.type === "emergency" ? "patient-chip-em" : ""}`}>
      <span className={`type-dot ${dotCls}`} />
      <span className="patient-id">{patient.label}</span>
      <span className="chip-type">{TYPE_LABEL[patient.type]}</span>
      <span className="chip-wait">{Math.round(patient.waited)}m</span>
      {showEta && patient.eta && <span className="eta-tag">{patient.eta}</span>}
    </div>
  );
}

export default function ClinicPanel({ title, subtitle, kind, data }) {
  const isOpt = kind === "optimized";
  const m = data.metrics;

  return (
    <section className={`clinic-panel ${isOpt ? "clinic-opt" : "clinic-base"}`}>
      <header className="clinic-head">
        <div className="clinic-heading">
          <div className="clinic-title-row">
            <h2>{title}</h2>
            <span className={`tag-pill ${isOpt ? "tag-teal" : "tag-amber"}`}>
              {isOpt ? "Smart System" : "No System"}
            </span>
          </div>
          <p className="muted">{subtitle}</p>
        </div>
        <div className="clinic-stats">
          <span>
            <strong>{m.seen}</strong>/{m.total_patients} seen
          </span>
          <span>
            <strong>{m.waiting}</strong> waiting
          </span>
        </div>
      </header>

      <div className="doctors-row">
        {data.doctors.map((doc) => {
          const st = STATUS_META[doc.status] || STATUS_META.free;
          const cur = doc.current;
          const pct =
            cur && cur.expected_total
              ? Math.min(100, Math.round((cur.elapsed / cur.expected_total) * 100))
              : 0;

          return (
            <div key={doc.id} className={`doc-box ${doc.status === "away" ? "doc-box-away" : ""}`}>
              <div className="doc-top">
                <div className="doc-identity">
                  <span className="doc-avatar">{doc.name.replace("Dr. ", "")}</span>
                  <div>
                    <span className="doc-name">
                      <Stethoscope size={13} /> {doc.name}
                    </span>
                    <span className="doc-seen">{doc.served_count} completed</span>
                  </div>
                </div>
                <span className={`status-pill ${st.cls}`}>
                  {doc.status === "away" && doc.away_remaining > 0
                    ? `Away · ${Math.ceil(doc.away_remaining)}m`
                    : st.label}
                </span>
              </div>

              {cur ? (
                <div className="doc-active">
                  <div className="doc-active-row">
                    <strong>{cur.label}</strong>
                    <span className={`type-badge type-${cur.type}`}>{TYPE_LABEL[cur.type]}</span>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${pct}%` }} />
                  </div>
                  <div className="doc-active-sub">
                    <span>{Math.round(cur.elapsed)}m elapsed</span>
                    {cur.expected_total && <span>est. {Math.round(cur.expected_total)}m</span>}
                  </div>
                </div>
              ) : (
                <div className="doc-idle">
                  {doc.status === "away"
                    ? "Temporarily unavailable"
                    : doc.status === "lunch"
                      ? "On lunch break"
                      : "Ready for next patient"}
                </div>
              )}

              <div className="doc-line">
                <div className="doc-line-head">
                  Queue <span className="line-count">{doc.queue.length}</span>
                </div>
                {doc.queue.length === 0 ? (
                  <div className="empty-text">No one waiting</div>
                ) : (
                  <div className="chips-col">
                    {doc.queue.slice(0, 3).map((p) => (
                      <PatientChip key={p.id} patient={p} showEta={isOpt} />
                    ))}
                    {doc.queue.length > 3 && (
                      <div className="more-text">+{doc.queue.length - 3} more waiting</div>
                    )}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {isOpt ? (
        <div className="shared-pool">
          <div className="pool-top">
            <span className="pool-label">
              <Users size={14} /> Shared Waiting Room
              <span className="pool-count">{data.pool.length}</span>
            </span>
            <span className="muted pool-hint">Next available doctor takes the next patient</span>
          </div>
          {data.pool.length === 0 ? (
            <div className="empty-text pool-empty">No walk-ins or emergencies waiting</div>
          ) : (
            <div className="pool-chips">
              {data.pool.slice(0, 8).map((p) => (
                <PatientChip key={p.id} patient={p} showEta />
              ))}
              {data.pool.length > 8 && (
                <div className="more-text">+{data.pool.length - 8} more</div>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="pool-muted">
          <Users size={14} />
          Walk-ins and emergencies wait in each doctor&apos;s individual line.
        </div>
      )}
    </section>
  );
}
