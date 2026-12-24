import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ackBabyAlert, getBabyAlert } from "../../services/API";
import { useNavigate } from "react-router-dom";
import {
  useBabyLog,
  useBabyLogActions,
  useBabySettings,
  useDeviceNowMs,
} from "../../hooks/useBabyLog";
import SwitchDisplayButton from "../../components/shared/SwitchDisplayButton";

const TYPES = {
  feed: { label: "Feed", icon: "🍼", color: "#4a9fe8" },
  diaper: { label: "Diaper", icon: "🧷", color: "#f09030" },
};

const ICON_BTN = {
  background: "none",
  border: "none",
  cursor: "pointer",
  fontSize: "1.2rem",
  color: "#5a7a9a",
  padding: "4px 2px",
  lineHeight: 1,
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

const oz = (n) => `${Number(n)} oz`;

// 5400 -> "1h 30m", 4530 -> "1h 15m 30s", 900 -> "15m"
function formatSeconds(total) {
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return [h && `${h}h`, m && `${m}m`, s && `${s}s`].filter(Boolean).join(" ") || "0s";
}

// A datetime-local value ("2026-12-24T16:30") for a time in ms, in this phone's zone.
function localInput(ms) {
  const d = new Date(ms - new Date(ms).getTimezoneOffset() * 60000);
  return d.toISOString().slice(0, 16);
}

function LogCard({ type, data, events, nowMs, todayKey, add, defaultOunces, overdue }) {
  const { label, icon, color } = TYPES[type];
  const isFeed = type === "feed";
  const [ounces, setOunces] = React.useState(defaultOunces ?? "");
  const [earlier, setEarlier] = React.useState(false);
  const [when, setWhen] = React.useState(() => localInput(nowMs));
  React.useEffect(() => setOunces(defaultOunces ?? ""), [defaultOunces]);

  const last = data?.last?.[type];
  const ofType = events.filter((e) => e.type === type);
  const today = ofType.filter((e) => new Date(e.at).toDateString() === todayKey);
  const todayOz = today.reduce((sum, e) => sum + (e.ounces || 0), 0);
  const busy = add.isPending && add.variables?.type === type;

  const log = (at) => {
    const body = { type };
    if (isFeed) body.ounces = ounces === "" ? null : Number(ounces);
    if (at) body.at = new Date(at).toISOString();
    add.mutate(body, {
      onSuccess: () => {
        setEarlier(false);
        setOunces(defaultOunces ?? "");
      },
    });
  };

  return (
    <div
      className="m-card"
      style={{
        margin: 0,
        textAlign: "center",
        ...(overdue ? { border: "2px solid #e05050", boxShadow: "0 0 12px #e0505055" } : {}),
      }}
    >
      <div style={{ fontSize: "2rem", lineHeight: 1 }}>{icon}</div>
      <div style={{ fontWeight: 700, color: "#c0d0e0", marginTop: 6 }}>{label}</div>
      <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: 6 }}>
        {last ? clock(last.at) : "—"}
        {isFeed && last?.ounces ? (
          <span style={{ fontSize: "0.85rem", color: "#8aa0b8" }}> · {oz(last.ounces)}</span>
        ) : null}
      </div>
      <div style={{ fontSize: "0.8rem", color: overdue ? "#e05050" : color }}>
        {last ? ago(nowMs - Date.parse(last.at)) : "nothing logged yet"}
      </div>
      <div style={{ fontSize: "0.7rem", color: "#5a7a9a", marginTop: 6 }}>
        {today.length} today{isFeed && todayOz ? ` · ${oz(Math.round(todayOz * 10) / 10)}` : ""} ·
        every {formatHours(averageGapHours(ofType))}
      </div>

      {isFeed && (
        <input
          className="m-input"
          type="number"
          inputMode="decimal"
          min="0.5"
          max="20"
          step="0.5"
          placeholder="Ounces (optional)"
          value={ounces}
          onChange={(e) => setOunces(e.target.value)}
          style={{ marginTop: 10, textAlign: "center" }}
        />
      )}

      {earlier ? (
        <>
          <input
            className="m-input"
            type="datetime-local"
            value={when}
            max={localInput(nowMs)}
            onChange={(e) => setWhen(e.target.value)}
            style={{ marginTop: 10 }}
          />
          <button
            className="m-btn m-btn-primary"
            style={{ marginTop: 8, width: "100%" }}
            disabled={busy || !when}
            onClick={() => log(when)}
          >
            {busy ? "Saving…" : `Log ${label} at this time`}
          </button>
        </>
      ) : (
        <button
          className="m-btn m-btn-primary"
          style={{ marginTop: 10, width: "100%" }}
          disabled={busy}
          onClick={() => log(null)}
        >
          {busy ? "Saving…" : `Log ${label} now`}
        </button>
      )}
      <button
        className="m-btn m-btn-neutral"
        style={{ marginTop: 6, width: "100%", fontSize: "0.8rem", height: "auto", padding: 6 }}
        onClick={() => {
          setWhen(localInput(nowMs));
          setEarlier((v) => !v);
        }}
      >
        {earlier ? "Use now instead" : "Pick an earlier time"}
      </button>
    </div>
  );
}

const ICON_ACTION = {
  background: "none",
  border: "none",
  color: "#5a7a9a",
  fontSize: "1rem",
  cursor: "pointer",
  padding: 6,
};

// Inline editor for one History row: the time, and the ounces for a feed.
function EditRow({ event, nowMs, edit, onDone }) {
  const isFeed = event.type === "feed";
  const [when, setWhen] = React.useState(() => localInput(Date.parse(event.at)));
  const [ounces, setOunces] = React.useState(event.ounces ?? "");
  const save = () => {
    const body = { id: event.id };
    const at = new Date(when).toISOString();
    if (Date.parse(at) !== Date.parse(event.at)) body.at = at;
    const nextOz = ounces === "" ? null : Number(ounces);
    if (isFeed && nextOz !== (event.ounces ?? null)) body.ounces = nextOz;
    if (Object.keys(body).length === 1) return onDone();
    edit.mutate(body, { onSuccess: onDone });
  };
  return (
    <div style={{ padding: "8px 12px", display: "flex", flexWrap: "wrap", gap: 8 }}>
      <input
        className="m-input"
        type="datetime-local"
        value={when}
        max={localInput(nowMs)}
        onChange={(e) => setWhen(e.target.value)}
        style={{ flex: "1 1 180px" }}
      />
      {isFeed && (
        <input
          className="m-input"
          type="number"
          inputMode="decimal"
          min="0.5"
          max="20"
          step="0.5"
          placeholder="oz"
          value={ounces}
          onChange={(e) => setOunces(e.target.value)}
          style={{ width: 80 }}
          aria-label="Ounces"
        />
      )}
      <button className="m-btn m-btn-primary" disabled={edit.isPending || !when} onClick={save}>
        {edit.isPending ? "Saving…" : "Save"}
      </button>
      <button className="m-btn m-btn-neutral" onClick={onDone}>
        Cancel
      </button>
      {edit.isError && (
        <div style={{ color: "#e05050", fontSize: "0.8rem", width: "100%" }}>
          {edit.error?.response?.data?.detail ?? "That did not save."}
        </div>
      )}
    </div>
  );
}

export default function Baby() {
  const navigate = useNavigate();
  const { data, dataUpdatedAt, isLoading, isError } = useBabyLog();
  const { data: settings } = useBabySettings();
  const { add, remove, edit } = useBabyLogActions();
  const [editing, setEditing] = React.useState(null);
  const nowMs = useDeviceNowMs(data, dataUpdatedAt);

  const events = data?.events ?? [];
  const todayKey = new Date(nowMs).toDateString();

  // Off until a max time is set in Baby Settings.
  const alertSeconds = settings?.feed_alert_seconds;
  const lastFeed = data?.last?.feed;
  const sinceFeedMs = lastFeed ? nowMs - Date.parse(lastFeed.at) : null;
  // The LED panel shows the alert until someone acknowledges it ("Got it",
  // a board button tap, or logging a feed).
  const qc = useQueryClient();
  const alertQ = useQuery({
    queryKey: ["babyAlert"],
    queryFn: getBabyAlert,
    enabled: Boolean(alertSeconds),
    refetchInterval: 15000,
  });
  const ack = useMutation({
    mutationFn: ackBabyAlert,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["babyAlert"] }),
  });
  const alertAcked = Boolean(alertQ.data?.alert?.acked);
  const feedOverdue = Boolean(
    alertSeconds && sinceFeedMs != null && sinceFeedMs > alertSeconds * 1000
  );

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
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <SwitchDisplayButton mode="baby" />
          <button style={ICON_BTN} aria-label="Settings" onClick={() => navigate("/baby/settings")}>
            ⚙
          </button>
        </div>
      </div>
      <div className="m-section-sub">Log now, or pick an earlier time to fill in</div>

      {isLoading ? (
        <div style={{ display: "flex", justifyContent: "center", padding: 40 }}>
          <div className="m-spinner m-spinner-lg" />
        </div>
      ) : isError ? (
        <div className="m-card">Could not load the baby log.</div>
      ) : (
        <>
          {feedOverdue && (
            <div
              role="alert"
              className="m-card"
              style={{
                margin: "0 0 10px",
                border: "2px solid #e05050",
                background: "#2a1214",
                color: "#ffb0b0",
                fontWeight: 600,
              }}
            >
              <div
                style={{
                  display: "flex",
                  gap: 10,
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <span>
                  🍼 It's been {ago(sinceFeedMs).replace(" ago", "")} since the last feed. The limit
                  is {formatSeconds(alertSeconds)}.
                  {alertAcked && (
                    <span style={{ fontWeight: 400, color: "#d09090" }}>
                      {" "}
                      Cleared from the board.
                    </span>
                  )}
                </span>
                {!alertAcked && (
                  <button
                    className="m-btn m-btn-danger"
                    style={{ flex: "none", height: "auto", padding: "6px 12px" }}
                    disabled={ack.isPending}
                    onClick={() => ack.mutate()}
                  >
                    {ack.isPending ? "…" : "Got it"}
                  </button>
                )}
              </div>
            </div>
          )}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: 10,
            }}
          >
            {Object.keys(TYPES).map((type) => (
              <LogCard
                key={type}
                type={type}
                data={data}
                events={events}
                nowMs={nowMs}
                todayKey={todayKey}
                add={add}
                defaultOunces={settings?.default_ounces}
                overdue={type === "feed" && feedOverdue}
              />
            ))}
          </div>
          {(add.isError || remove.isError) && (
            <div className="m-section-sub" style={{ color: "#e05050", marginTop: 8 }}>
              {add.error?.response?.data?.detail ?? "That did not save. Try again."}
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
                    {editing === e.id ? (
                      <EditRow
                        event={e}
                        nowMs={nowMs}
                        edit={edit}
                        onDone={() => {
                          edit.reset();
                          setEditing(null);
                        }}
                      />
                    ) : (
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
                          {e.ounces ? (
                            <span style={{ color: "#8aa0b8" }}> · {oz(e.ounces)}</span>
                          ) : null}
                        </span>
                        <button
                          aria-label={`Edit ${t.label} at ${clock(e.at)}`}
                          onClick={() => setEditing(e.id)}
                          style={ICON_ACTION}
                        >
                          ✎
                        </button>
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
                    )}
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
