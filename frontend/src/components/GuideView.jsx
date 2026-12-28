import React from "react";
import { Calendar, Clock, GitBranch, Play, Sparkles } from "lucide-react";

export default function GuideView({ onRunOutageDemo }) {
  return (
    <div className="guide-stack">
      <div className="card guide-hero">
        <span className="eyebrow">Interactive walkthrough</span>
        <h2>What This Simulator Demonstrates</h2>
        <p className="guide-lead">
          Both clinics receive the <strong>exact same patients</strong> — same arrival times, visit types,
          ages, no-shows, and disruptions. The only difference is how appointments are spaced, how
          walk-ins are routed, and how wait times are predicted.
        </p>
        <div className="guide-actions">
          <button type="button" className="btn btn-teal" onClick={onRunOutageDemo}>
            <Play size={14} /> Run 1-Click Doctor Outage Demo
          </button>
        </div>
      </div>

      <div className="guide-grid">
        <div className="card guide-card">
          <div className="guide-icon"><Calendar size={18} /></div>
          <h3>1. Smarter Appointment Spacing</h3>
          <p>
            Baseline books slots randomly, creating morning and post-lunch traffic jams.
            Optimized spreads bookings evenly — or uses Google OR-Tools CP-SAT weighted by
            XGBoost duration and no-show predictions.
          </p>
        </div>

        <div className="card guide-card">
          <div className="guide-icon"><GitBranch size={18} /></div>
          <h3>2. Shared Pool &amp; Auto-Rerouting</h3>
          <p>
            In Baseline, walk-ins pick one line and stay stuck even if that doctor is delayed or away.
            In Optimized, walk-ins and emergencies share one waiting pool and go to whichever doctor
            frees up first.
          </p>
        </div>

        <div className="card guide-card">
          <div className="guide-icon"><Clock size={18} /></div>
          <h3>3. Monte Carlo Wait ETAs</h3>
          <p>
            Instead of multiplying queue length by a fixed average, Optimized replays the live queue
            20× using predicted consultation durations and no-show odds to display realistic
            10th–90th percentile ranges.
          </p>
        </div>

        <div className="card guide-card">
          <div className="guide-icon"><Sparkles size={18} /></div>
          <h3>4. Fair Side-by-Side Testing</h3>
          <p>
            Every patient ID (e.g. <code>P042</code>) is identical across both panels. Step forward in
            time, inject emergencies or walk-ins, or mark any doctor away to see how both clinics react.
          </p>
        </div>
      </div>
    </div>
  );
}
