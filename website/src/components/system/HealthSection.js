import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { getSystemHealth } from "../../services/API";

// Pi 4 heat bands. It starts slowing itself down at 80°C (and a soft limit can
// kick in at 60°C on some boards), so 70°C is the "warm" line.
const TEMP_WARM = 70;
const TEMP_HOT = 80;
const RANGES = [
  { hours: 24, label: "24 hours" },
  { hours: 168, label: "7 days" },
];

// `vcgencmd get_throttled` flag -> plain label.
const THROTTLE_LABELS = {
  under_voltage: "Low power now",
  freq_capped: "Speed capped now",
  throttled: "Slowed now",
  soft_temp_limit: "Heat limit now",
  under_voltage_since_boot: "Low power since boot",
  freq_capped_since_boot: "Speed capped since boot",
  throttled_since_boot: "Slowed since boot",
  soft_temp_limit_since_boot: "Heat limit since boot",
};

function tempStatus(t) {
  if (t == null) return { label: "—", badge: "m-badge-gray" };
  if (t >= TEMP_HOT) return { label: "Hot", badge: "m-badge-red" };
  if (t >= TEMP_WARM) return { label: "Warm", badge: "m-badge-warm" };
  return { label: "OK", badge: "m-badge-green" };
}

// Badge colour for the chart's highest reading.
function peakBadge(key, v) {
  if (key === "temp") return tempStatus(v).badge;
  if (key === "mem") return v >= 90 ? "m-badge-red" : v >= 80 ? "m-badge-warm" : "m-badge-green";
  return "m-badge-gray";
}

// Usable memory from /proc/meminfo, e.g. 415 -> "415 MB", 3796 -> "3.7 GB".
function formatRam(mb) {
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${mb} MB`;
}

function formatUptime(seconds) {
  if (seconds == null) return "—";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

function formatTime(epoch, withDay) {
  const d = new Date(epoch * 1000);
  return d.toLocaleString([], {
    ...(withDay ? { weekday: "short" } : {}),
    hour: "numeric",
    minute: "2-digit",
  });
}

function Stat({ label, value, sub }) {
  return (
    <div
      style={{
        background: "#0b1726",
        border: "1px solid #1a2a40",
        borderRadius: 10,
        padding: "10px 12px",
        minWidth: 0,
      }}
    >
      <div style={{ color: "#5a7a9a", fontSize: "0.68rem", fontWeight: 700 }}>{label}</div>
      <div style={{ color: "#e6eef7", fontSize: "1.25rem", fontWeight: 700, marginTop: 2 }}>
        {value}
      </div>
      {sub && <div style={{ color: "#8a9ab0", fontSize: "0.68rem", marginTop: 2 }}>{sub}</div>}
    </div>
  );
}

// Metrics the history chart can show. Each sample has temp (°C), cpu (%) and
// mem (%). `guides` are dashed lines with a short label.
const METRICS = [
  {
    key: "temp",
    label: "CPU Temp",
    unit: "°C",
    aria: "CPU temperature over time",
    range: (vals) => [
      Math.floor(Math.min(40, ...vals) / 10) * 10,
      Math.ceil(Math.max(TEMP_HOT + 5, ...vals) / 10) * 10,
    ],
    guides: [
      { v: TEMP_WARM, label: "warm" },
      { v: TEMP_HOT, label: "slows down" },
    ],
    note: "Under 70°C is fine. The Pi slows itself down at 80°C.",
  },
  {
    key: "cpu",
    label: "CPU Use",
    unit: "%",
    aria: "CPU use over time",
    range: () => [0, 100],
    guides: [],
    note: "How busy the processor is. Short spikes are normal.",
  },
  {
    key: "mem",
    label: "Memory",
    unit: "%",
    aria: "Memory use over time",
    range: () => [0, 100],
    guides: [
      { v: 80, label: "getting full" },
      { v: 90, label: "near limit" },
    ],
    note: "Under 80% is fine. A line that keeps climbing can mean a leak.",
  },
];

// One line of a logged metric. Dashed guide lines mark its warning bands; tap
// or drag across the chart to read a point.
function HistoryChart({ samples, withDay, metric }) {
  const points = samples.filter((s) => s[metric.key] != null);
  const [hover, setHover] = React.useState(null);
  const svgRef = React.useRef(null);

  if (points.length < 2) {
    return (
      <div style={{ color: "#8a9ab0", fontSize: "0.75rem", padding: "12px 0" }}>
        Not enough readings yet. The Pi saves one every 10 minutes.
      </div>
    );
  }

  const W = 320;
  const H = 150;
  const pad = { l: 30, r: 8, t: 8, b: 20 };
  const t0 = points[0].t;
  const t1 = points[points.length - 1].t;
  const vals = points.map((p) => p[metric.key]);
  const [yMin, yMax] = metric.range(vals);
  const step = (yMax - yMin) / 5 >= 15 ? 20 : 10;
  const x = (t) => pad.l + ((t - t0) / Math.max(t1 - t0, 1)) * (W - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - yMin) / (yMax - yMin)) * (H - pad.t - pad.b);
  const path = points
    .map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p[metric.key]).toFixed(1)}`)
    .join("");
  const ticks = [];
  for (let v = yMin; v <= yMax; v += step) ticks.push(v);
  const short = metric.unit === "°C" ? "°" : metric.unit;

  const pick = (clientX) => {
    const rect = svgRef.current.getBoundingClientRect();
    const sx = ((clientX - rect.left) / rect.width) * W;
    let best = points[0];
    for (const p of points) if (Math.abs(x(p.t) - sx) < Math.abs(x(best.t) - sx)) best = p;
    setHover(best);
  };

  const readout = (p) =>
    [
      p.temp != null ? `${p.temp}°C` : null,
      p.cpu != null ? `CPU ${p.cpu}%` : null,
      p.mem != null ? `Mem ${p.mem}%` : null,
    ]
      .filter(Boolean)
      .join(" · ");

  return (
    <div>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        style={{ width: "100%", height: "auto", display: "block", touchAction: "pan-y" }}
        onPointerMove={(e) => pick(e.clientX)}
        onPointerDown={(e) => pick(e.clientX)}
        onPointerLeave={() => setHover(null)}
        role="img"
        aria-label={metric.aria}
      >
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke="#1a2a40" strokeWidth="1" />
            <text x={pad.l - 6} y={y(v) + 3} fill="#5a7a9a" fontSize="9" textAnchor="end">
              {v}
              {short}
            </text>
          </g>
        ))}
        {metric.guides.map((g) => (
          <g key={`g${g.v}`}>
            <line
              x1={pad.l}
              x2={W - pad.r}
              y1={y(g.v)}
              y2={y(g.v)}
              stroke="#8a9ab0"
              strokeWidth="1"
              strokeDasharray="3 3"
            />
            <text x={W - pad.r} y={y(g.v) - 3} fill="#8a9ab0" fontSize="8" textAnchor="end">
              {g.label}
            </text>
          </g>
        ))}
        <path d={path} fill="none" stroke="#4a9fe8" strokeWidth="2" strokeLinejoin="round" />
        <text x={pad.l} y={H - 5} fill="#5a7a9a" fontSize="9">
          {formatTime(t0, withDay)}
        </text>
        <text x={W - pad.r} y={H - 5} fill="#5a7a9a" fontSize="9" textAnchor="end">
          {formatTime(t1, withDay)}
        </text>
        {hover && (
          <g>
            <line
              x1={x(hover.t)}
              x2={x(hover.t)}
              y1={pad.t}
              y2={H - pad.b}
              stroke="#c0d0e0"
              strokeWidth="1"
            />
            <circle
              cx={x(hover.t)}
              cy={y(hover[metric.key])}
              r="4"
              fill="#4a9fe8"
              stroke="#0f1e30"
              strokeWidth="2"
            />
          </g>
        )}
      </svg>
      <div style={{ color: "#c0d0e0", fontSize: "0.75rem", minHeight: "1.2em", marginTop: 4 }}>
        {hover
          ? `${formatTime(hover.t, true)} · ${readout(hover)}`
          : "Tap the chart to read a point."}
      </div>
    </div>
  );
}

export default function HealthSection() {
  const [hours, setHours] = React.useState(24);
  const [metricKey, setMetricKey] = React.useState("temp");
  const metric = METRICS.find((m) => m.key === metricKey) ?? METRICS[0];
  const { data, isLoading, isError } = useQuery({
    queryKey: ["systemHealth", hours],
    queryFn: () => getSystemHealth(hours),
    refetchInterval: 15000,
  });

  const cur = data?.current ?? {};
  const history = data?.history ?? [];
  const status = tempStatus(cur.temp_c);
  const flags = cur.throttled?.flags ?? [];
  const peak = history.reduce(
    (m, s) => (s[metric.key] != null && s[metric.key] > m ? s[metric.key] : m),
    -Infinity
  );

  return (
    <>
      <div className="m-card">
        <div className="m-card-title">Right Now</div>
        {isError && (
          <div style={{ color: "#e05050", fontSize: "0.8rem", marginBottom: 8 }}>
            Couldn&apos;t load stats.
          </div>
        )}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          <div style={{ gridColumn: "1 / -1" }}>
            <Stat
              label="Device"
              value={cur.model ? cur.model.replace(/^Raspberry Pi /, "Pi ") : isLoading ? "…" : "—"}
              sub={[
                cur.cpu_count ? `${cur.cpu_count} cores` : null,
                cur.memory ? `${formatRam(cur.memory.total_mb)} memory` : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            />
          </div>
          <Stat
            label="CPU Temp"
            value={cur.temp_c != null ? `${cur.temp_c}°C` : isLoading ? "…" : "—"}
            sub={<span className={`m-badge ${status.badge}`}>{status.label}</span>}
          />
          <Stat
            label="CPU Use"
            value={cur.cpu_percent != null ? `${cur.cpu_percent}%` : isLoading ? "…" : "—"}
            sub={cur.load ? `Load ${cur.load.join(" / ")}` : null}
          />
          <Stat
            label="Memory"
            value={cur.memory ? `${cur.memory.percent}%` : "—"}
            sub={cur.memory ? `${cur.memory.used_mb} / ${cur.memory.total_mb} MB` : null}
          />
          <Stat
            label="Storage"
            value={cur.disk ? `${cur.disk.percent}%` : "—"}
            sub={cur.disk ? `${cur.disk.used_gb} / ${cur.disk.total_gb} GB` : null}
          />
          <Stat label="Uptime" value={formatUptime(cur.uptime_seconds)} sub="Since last restart" />
          <Stat
            label="Power & Speed"
            value={cur.throttled ? (flags.length ? "Issue" : "Good") : "—"}
            sub={
              cur.throttled
                ? flags.length
                  ? flags.map((f) => THROTTLE_LABELS[f] ?? f).join(", ")
                  : "No slowdowns"
                : null
            }
          />
        </div>
      </div>

      <div className="m-card">
        <div className="m-card-title">{metric.label} History</div>
        <div className="m-btn-row" style={{ marginBottom: 8 }}>
          {METRICS.map((m) => (
            <button
              key={m.key}
              className={`m-btn ${metricKey === m.key ? "m-btn-active" : "m-btn-neutral"}`}
              style={{ height: 36, fontSize: "0.8rem" }}
              onClick={() => setMetricKey(m.key)}
              aria-pressed={metricKey === m.key}
            >
              {m.label}
            </button>
          ))}
        </div>
        <div className="m-btn-row" style={{ marginBottom: 10 }}>
          {RANGES.map((r) => (
            <button
              key={r.hours}
              className={`m-btn ${hours === r.hours ? "m-btn-active" : "m-btn-neutral"}`}
              style={{ height: 36, fontSize: "0.8rem" }}
              onClick={() => setHours(r.hours)}
            >
              {r.label}
            </button>
          ))}
        </div>
        <HistoryChart samples={history} withDay={hours > 24} metric={metric} />
        {history.length > 0 && Number.isFinite(peak) && (
          <div className="m-status-row" style={{ marginTop: 6 }}>
            <span className="m-label">Highest</span>
            <span className={`m-badge ${peakBadge(metric.key, peak)}`}>
              {peak}
              {metric.unit}
              {metric.key === "temp" ? ` · ${tempStatus(peak).label}` : ""}
            </span>
          </div>
        )}
        <div className="m-form-desc" style={{ marginTop: 6 }}>
          Saved every 10 minutes, kept for 7 days. {metric.note}
        </div>
      </div>
    </>
  );
}
