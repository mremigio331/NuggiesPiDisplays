import * as React from "react";
import { useDeviceInfo, useSaveDeviceInfoSettings } from "../../hooks/useDeviceInfo";
import SwitchDisplayButton from "../../components/shared/SwitchDisplayButton";

const STAT_LABELS = {
  temp: "Temperature",
  cpu: "CPU",
  memory: "Memory",
  disk: "Disk",
  uptime: "Uptime",
};

function formatUptime(seconds) {
  if (typeof seconds !== "number") return "—";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ${String(minutes % 60).padStart(2, "0")}m`;
  return `${Math.floor(hours / 24)}d ${hours % 24}h`;
}

function formatTemp(c, unit) {
  if (typeof c !== "number") return "—";
  return unit === "celsius" ? `${c.toFixed(0)}°C` : `${((c * 9) / 5 + 32).toFixed(0)}°F`;
}

function statText(key, stats, unit) {
  if (key === "temp") return formatTemp(stats.temp_c, unit);
  if (key === "uptime") return formatUptime(stats.uptime_seconds);
  if (key === "cpu") {
    return typeof stats.cpu_percent === "number" ? `${stats.cpu_percent.toFixed(0)}%` : "—";
  }
  const part = stats[key];
  if (!part) return "—";
  const size =
    key === "memory"
      ? `${part.used_mb} / ${part.total_mb} MB`
      : `${part.used_gb} / ${part.total_gb} GB`;
  return `${part.percent.toFixed(0)}% · ${size}`;
}

function Row({ label, children }) {
  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        gap: 12,
        padding: "8px 0",
        borderBottom: "1px solid #1e3044",
      }}
    >
      <span style={{ color: "#8aa0b8" }}>{label}</span>
      <span style={{ fontWeight: 700, textAlign: "right" }}>{children}</span>
    </div>
  );
}

export default function DeviceInfo() {
  const { data, isLoading, isError } = useDeviceInfo();
  const save = useSaveDeviceInfoSettings();
  const [draft, setDraft] = React.useState(null);

  const saved = data?.settings;
  const form = draft ?? saved;
  const stats = data?.stats ?? {};
  const dirty =
    draft &&
    saved &&
    (draft.temp_unit !== saved.temp_unit || draft.stats.join() !== saved.stats.join());
  const sameStat = form && form.stats[0] === form.stats[1];

  const setSlot = (i, value) => {
    const next = [...form.stats];
    next[i] = value;
    setDraft({ ...form, stats: next });
  };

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
          Device Info
        </div>
        <SwitchDisplayButton mode="device" />
      </div>
      <div className="m-section-sub">How to find this display, and how it is doing</div>

      {isLoading ? (
        <div style={{ display: "flex", justifyContent: "center", padding: 40 }}>
          <div className="m-spinner m-spinner-lg" />
        </div>
      ) : isError || !data ? (
        <div className="m-card">Could not load the device info.</div>
      ) : (
        <>
          <div className="m-card">
            <div style={{ fontWeight: 700, color: "#c0d0e0", marginBottom: 4 }}>Address</div>
            <Row label="Name">{data.hostname}</Row>
            <Row label="Web address">
              <a href={`http://${data.mdns_name}`} style={{ color: "#4a9fe8" }}>
                {data.mdns_name}
              </a>
            </Row>
            <Row label="IP address">{data.ip ?? "no network"}</Row>
            <Row label="Model">{stats.model ?? "—"}</Row>
            <div className="m-section-sub" style={{ marginTop: 8 }}>
              Open {data.mdns_name} on any phone or computer on the same WiFi. If that does not
              load, use the IP address.
            </div>
          </div>

          <div className="m-card">
            <div style={{ fontWeight: 700, color: "#c0d0e0", marginBottom: 4 }}>Live stats</div>
            {Object.keys(STAT_LABELS).map((key) => (
              <Row key={key} label={STAT_LABELS[key]}>
                {statText(key, stats, form?.temp_unit)}
              </Row>
            ))}
          </div>

          {form && (
            <div className="m-card">
              <div style={{ fontWeight: 700, color: "#c0d0e0", marginBottom: 8 }}>
                On the display
              </div>
              <div className="m-section-sub">The panel shows the name, the IP and two stats.</div>
              {[0, 1].map((i) => (
                <label key={i} style={{ display: "block", marginTop: 10 }}>
                  <span style={{ color: "#8aa0b8", fontSize: "0.8rem" }}>Stat {i + 1}</span>
                  <select
                    className="m-input"
                    value={form.stats[i]}
                    onChange={(e) => setSlot(i, e.target.value)}
                    style={{ width: "100%" }}
                  >
                    {Object.entries(STAT_LABELS).map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
              <label style={{ display: "block", marginTop: 10 }}>
                <span style={{ color: "#8aa0b8", fontSize: "0.8rem" }}>Temperature in</span>
                <select
                  className="m-input"
                  value={form.temp_unit}
                  onChange={(e) => setDraft({ ...form, temp_unit: e.target.value })}
                  style={{ width: "100%" }}
                >
                  <option value="fahrenheit">Fahrenheit</option>
                  <option value="celsius">Celsius</option>
                </select>
              </label>
              {sameStat && (
                <div className="m-section-sub" style={{ color: "#e05050", marginTop: 8 }}>
                  Pick two different stats.
                </div>
              )}
              {save.isError && (
                <div className="m-section-sub" style={{ color: "#e05050", marginTop: 8 }}>
                  That did not save. Try again.
                </div>
              )}
              <button
                className="m-btn m-btn-primary"
                style={{ marginTop: 12, width: "100%" }}
                disabled={!dirty || sameStat || save.isPending}
                onClick={() => save.mutate(draft, { onSuccess: () => setDraft(null) })}
              >
                {save.isPending ? "Saving…" : "Save"}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
