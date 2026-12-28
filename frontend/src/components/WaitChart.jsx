import React from "react";

function fmtClock(min) {
  const m = Math.round(min);
  const hh = String(9 + Math.floor(m / 60)).padStart(2, "0");
  const mm = String(m % 60).padStart(2, "0");
  return `${hh}:${mm}`;
}

export default function WaitChart({ history, lunch = [240, 300], maxTime = 600 }) {
  const W = 680;
  const H = 210;
  const pad = { top: 16, right: 18, bottom: 30, left: 42 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const maxY = Math.max(20, ...history.flatMap((p) => [p.baseAvg, p.optAvg]));
  const yCeil = Math.ceil(maxY / 10) * 10;

  const xScale = (t) => pad.left + (Math.min(Math.max(t, 0), maxTime) / maxTime) * plotW;
  const yScale = (v) => pad.top + plotH - (v / yCeil) * plotH;

  const toPath = (key) => {
    if (history.length < 2) return "";
    return history
      .map((pt, idx) => `${idx === 0 ? "M" : "L"}${xScale(pt.now).toFixed(1)},${yScale(pt[key]).toFixed(1)}`)
      .join(" ");
  };

  const lunchX1 = xScale(lunch[0]);
  const lunchX2 = xScale(lunch[1]);
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * yCeil));
  const xTicks = [0, 120, 240, 360, 480, 600].filter((t) => t <= maxTime);

  return (
    <div className="chart-wrap">
      <div className="chart-header">
        <div>
          <h3>Average Wait Over the Day</h3>
          <p className="muted">Lower is better · compare how queues build up and clear out</p>
        </div>
        <div className="chart-legend">
          <span className="legend-item">
            <span className="swatch swatch-base" /> Baseline
          </span>
          <span className="legend-item">
            <span className="swatch swatch-opt" /> Optimized
          </span>
          <span className="legend-item">
            <span className="swatch swatch-lunch" /> Lunch · 13:00–14:00
          </span>
        </div>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="wait-svg" role="img" aria-label="Average wait time chart">
        <rect
          x={lunchX1}
          y={pad.top}
          width={Math.max(0, lunchX2 - lunchX1)}
          height={plotH}
          className="chart-lunch-band"
        />

        {yTicks.map((val) => {
          const y = yScale(val);
          return (
            <g key={val}>
              <line
                x1={pad.left}
                y1={y}
                x2={W - pad.right}
                y2={y}
                className={val === 0 ? "chart-axis-line" : "chart-grid"}
              />
              <text x={pad.left - 10} y={y + 4} textAnchor="end" fontSize="11" className="chart-axis">
                {val}m
              </text>
            </g>
          );
        })}

        {xTicks.map((t) => {
          const x = xScale(t);
          return (
            <text key={t} x={x} y={H - 8} textAnchor="middle" fontSize="11" className="chart-axis">
              {fmtClock(t)}
            </text>
          );
        })}

        {history.length >= 2 && (
          <>
            <path d={toPath("baseAvg")} fill="none" stroke="#d97706" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" />
            <path d={toPath("optAvg")} fill="none" stroke="#4f46e5" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" />
          </>
        )}

        {history.length < 2 && (
          <text x={pad.left + plotW / 2} y={pad.top + plotH / 2} textAnchor="middle" className="chart-empty">
            Advance the clock to see the wait trend
          </text>
        )}

        {history.length > 0 && (() => {
          const last = history[history.length - 1];
          const cx = xScale(last.now);
          return (
            <>
              <circle cx={cx} cy={yScale(last.baseAvg)} r="4" fill="#d97706" stroke="#ffffff" strokeWidth="2" />
              <circle cx={cx} cy={yScale(last.optAvg)} r="4" fill="#4f46e5" stroke="#ffffff" strokeWidth="2" />
            </>
          );
        })()}
      </svg>
    </div>
  );
}
