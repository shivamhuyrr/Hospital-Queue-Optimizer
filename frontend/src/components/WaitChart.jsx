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

  const toArea = (key) => {
    if (history.length < 2) return "";
    const line = history
      .map((pt, idx) => `${idx === 0 ? "M" : "L"}${xScale(pt.now).toFixed(1)},${yScale(pt[key]).toFixed(1)}`)
      .join(" ");
    const baselineY = pad.top + plotH;
    return `${line} L${xScale(history[history.length - 1].now).toFixed(1)},${baselineY} L${xScale(history[0].now).toFixed(1)},${baselineY} Z`;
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
        <defs>
          <linearGradient id="areaOpt" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#14b8a6" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#14b8a6" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="areaBase" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.14" />
            <stop offset="100%" stopColor="#f59e0b" stopOpacity="0" />
          </linearGradient>
        </defs>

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
              <line x1={pad.left} y1={y} x2={W - pad.right} y2={y} className="chart-grid" />
              <text x={pad.left - 10} y={y + 4} textAnchor="end" fontSize="11" className="chart-axis">
                {val}m
              </text>
            </g>
          );
        })}

        {xTicks.map((t) => {
          const x = xScale(t);
          return (
            <g key={t}>
              <line x1={x} y1={pad.top} x2={x} y2={pad.top + plotH} className="chart-grid-v" />
              <text x={x} y={H - 8} textAnchor="middle" fontSize="11" className="chart-axis">
                {fmtClock(t)}
              </text>
            </g>
          );
        })}

        {history.length >= 2 && (
          <>
            <path d={toArea("baseAvg")} fill="url(#areaBase)" />
            <path d={toArea("optAvg")} fill="url(#areaOpt)" />
            <path d={toPath("baseAvg")} fill="none" stroke="#f59e0b" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            <path d={toPath("optAvg")} fill="none" stroke="#2dd4bf" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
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
              <circle cx={cx} cy={yScale(last.baseAvg)} r="4.5" fill="#f59e0b" stroke="#0b1424" strokeWidth="2" />
              <circle cx={cx} cy={yScale(last.optAvg)} r="4.5" fill="#2dd4bf" stroke="#0b1424" strokeWidth="2" />
            </>
          );
        })()}
      </svg>
    </div>
  );
}
