import * as React from "react";
import { useBabyLog, useBabyLogActions, useDeviceNowMs } from "../../hooks/useBabyLog";
import SwitchDisplayButton from "../../components/shared/SwitchDisplayButton";

const TYPES = {
  feed: { label: "Feed", icon: "🍼", color: "#4a9fe8" },
  diaper: { label: "Diaper", icon: "🧷", color: "#f09030" },
};

// 5m ago, 2h 05m ago, 1d 3h ago.
function ago(ms) {
  const minutes = Math.max(0, Math.floor(ms / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ${String(minutes % 60).padStart(2, "0")}m ago`;
  return `${Math.floor(hours / 24)}d ${hours % 24}h ago`;
}

// Times show in this phone's local time.
function clock(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function dayLabel(iso, nowMs) {
  const d = new Date(iso);
  const today = new Date(nowMs);
  const yesterday = new Date(nowMs - 86400000);
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === yesterday.toDateString()) return "Yesterday";
  return d.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
}

// Average hours between the most recent events of one type (events are newest first).
function averageGapHours(events) {
  const times = events.slice(0, 10).map((e) => Date.parse(e.at));
  if (times.length < 2) return null;
  return (times[0] - times[times.length - 1]) / (times.length - 1) / 3600000;
}

function formatHours(h) {
  if (h == null) return "—";
  const minutes = Math.round(h * 60);
  return minutes < 60 ? `${minutes}m` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

export default function Baby() {
  const { data, dataUpdatedAt, isLoading, isError } = useBabyLog();
  const { add, remove } = useBabyLogActions();
  const nowMs = useDeviceNowMs(data, dataUpdatedAt);

  const events = data?.events ?? [];
  const todayKey = new Date(nowMs).toDateString();

  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 4,
        }}
      >
        <div className="m-section-title" style={{ margin: 0 }}>
          Baby
        </div>
        <SwitchDisplayButton mode="baby" />
      </div>
      <div className="m-section-sub">Tap when the baby is fed or changed</div>

      {isLoading ? (
        <div style={{ display: "flex", justifyContent: "center", padding: 40 }}>
          <div className="m-spinner m-spinner-lg" />
        </div>
      ) : isError ? (
        <div className="m-card">Could not load the baby log.</div>
      ) : (
        <>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: 10,
            }}
          >
            {Object.entries(TYPES).map(([type, { label, icon, color }]) => {
              const last = data?.last?.[type];
              const ofType = events.filter((e) => e.type === type);
              const today = ofType.filter((e) => new Date(e.at).toDateString() === todayKey);
              return (
                <div key={type} className="m-card" style={{ margin: 0, textAlign: "center" }}>
                  <div style={{ fontSize: "2rem", lineHeight: 1 }}>{icon}</div>
                  <div style={{ fontWeight: 700, color: "#c0d0e0", marginTop: 6 }}>{label}</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: 6 }}>
                    {last ? clock(last.at) : "—"}
                  </div>
                  <div style={{ fontSize: "0.8rem", color }}>
                    {last ? ago(nowMs - Date.parse(last.at)) : "nothing logged yet"}
                  </div>
                  <div style={{ fontSize: "0.7rem", color: "#5a7a9a", marginTop: 6 }}>
                    {today.length} today · every {formatHours(averageGapHours(ofType))}
                  </div>
                  <button
                    className="m-btn m-btn-primary"
                    style={{ marginTop: 10, width: "100%" }}
                    disabled={add.isPending}
                    onClick={() => add.mutate(type)}
                  >
                    {add.isPending && add.variables === type ? "Saving…" : `Log ${label}`}
                  </button>
                </div>
              );
            })}
          </div>
          {(add.isError || remove.isError) && (
            <div className="m-section-sub" style={{ color: "#e05050", marginTop: 8 }}>
              That did not save. Try again.
            </div>
          )}

          <div className="m-section-title" style={{ marginTop: 20 }}>
            History
          </div>
          {events.length === 0 ? (
            <div className="m-section-sub">Nothing logged yet.</div>
          ) : (
            <div className="m-card" style={{ margin: 0, padding: 0 }}>
              {events.map((e, i) => {
                const t = TYPES[e.type];
                const day = dayLabel(e.at, nowMs);
                const newDay = i === 0 || day !== dayLabel(events[i - 1].at, nowMs);
                return (
                  <React.Fragment key={e.id}>
                    {newDay && (
                      <div
                        style={{
                          padding: "8px 12px 4px",
                          fontSize: "0.7rem",
                          color: "#5a7a9a",
                          textTransform: "uppercase",
                        }}
                      >
                        {day}
                      </div>
                    )}
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        padding: "8px 12px",
                      }}
                    >
                      <span style={{ fontSize: "1.2rem" }}>{t.icon}</span>
                      <span style={{ flex: 1 }}>
                        <span style={{ color: t.color, fontWeight: 700 }}>{t.label}</span>{" "}
                        {clock(e.at)}
                      </span>
                      <button
                        aria-label={`Delete ${t.label} at ${clock(e.at)}`}
                        disabled={remove.isPending}
                        onClick={() => {
                          if (window.confirm(`Delete this ${t.label.toLowerCase()}?`)) {
                            remove.mutate(e.id);
                          }
                        }}
                        style={{
                          background: "none",
                          border: "none",
                          color: "#5a7a9a",
                          fontSize: "1rem",
                          cursor: "pointer",
                          padding: 6,
                        }}
                      >
                        ✕
                      </button>
                    </div>
                  </React.Fragment>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
