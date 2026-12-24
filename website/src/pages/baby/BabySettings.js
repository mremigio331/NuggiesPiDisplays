import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import SettingsHeader from "../../components/shared/SettingsHeader";
import LoadingSpinner from "../../components/shared/LoadingSpinner";
import { useBabySettings } from "../../hooks/useBabyLog";
import { updateBabySettings } from "../../services/API";
import { useNotify } from "../../hooks/useNotify";

export default function BabySettings() {
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const { data, isLoading, isError } = useBabySettings();
  const saved = data?.default_ounces ?? "";
  const [ounces, setOunces] = React.useState("");
  React.useEffect(() => setOunces(saved), [saved]);
  // Feed alert dial: hours and minutes, up to 24 hours. 0 = off.
  const savedSeconds = data?.feed_alert_seconds ?? 0;
  const split = (t) => ({ h: Math.floor(t / 3600), m: Math.floor((t % 3600) / 60) });
  const [dial, setDial] = React.useState(split(0));
  React.useEffect(() => setDial(split(savedSeconds)), [savedSeconds]);
  const setPart = (part, value) =>
    setDial((d) => (part === "h" && value === 24 ? { h: 24, m: 0 } : { ...d, [part]: value }));
  const dialSeconds = dial.h * 3600 + dial.m * 60;

  const saveField = async (body) => {
    const id = start();
    try {
      qc.setQueryData(["babySettings"], await updateBabySettings(body));
      ok(id);
    } catch (err) {
      fail(id, new Error(err?.response?.data?.detail ?? err.message));
    }
  };

  const save = async (value) => {
    const id = start();
    try {
      qc.setQueryData(["babySettings"], await updateBabySettings({ default_ounces: value }));
      ok(id);
    } catch (err) {
      fail(id, new Error(err?.response?.data?.detail ?? err.message));
    }
  };

  return (
    <div>
      <SettingsHeader title="Baby Settings" backTo="/baby" />
      {isLoading ? (
        <LoadingSpinner />
      ) : isError ? (
        <div className="m-card" style={{ color: "#e05050" }}>
          Could not load Baby settings.
        </div>
      ) : (
        <div className="m-card">
          <div className="m-card-title">Default feed amount</div>
          <div className="m-form-desc" style={{ marginBottom: 10 }}>
            Fills in the ounces when you log a feed. Siri and shortcuts use it too. Leave it empty
            to log feeds with no amount.
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              className="m-input"
              type="number"
              inputMode="decimal"
              min="0.5"
              max="20"
              step="0.5"
              placeholder="No default"
              value={ounces}
              onChange={(e) => setOunces(e.target.value)}
              style={{ width: 120 }}
            />
            <span style={{ color: "#8aa0b8" }}>oz</span>
            {String(ounces) !== String(saved) && (
              <button
                className="m-btn m-btn-primary"
                onClick={() => save(ounces === "" ? null : Number(ounces))}
              >
                Save
              </button>
            )}
            {saved !== "" && String(ounces) === String(saved) && (
              <button className="m-btn m-btn-neutral" onClick={() => save(null)}>
                Clear
              </button>
            )}
          </div>
        </div>
      )}
      {!isLoading && !isError && (
        <div className="m-card">
          <div className="m-card-title">Feed alert</div>
          <div className="m-form-desc" style={{ marginBottom: 10 }}>
            Shows an alert and a red border on the Baby page when the last feed is older than this.
            {savedSeconds ? "" : " Off until you set a time."}
          </div>
          <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
            {[
              ["h", 25, "hr"],
              ["m", 60, "min"],
            ].map(([part, count, label]) => (
              <label key={part} style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <select
                  className="m-select"
                  aria-label={label}
                  value={dial[part]}
                  disabled={part !== "h" && dial.h === 24}
                  onChange={(e) => setPart(part, Number(e.target.value))}
                  style={{ width: 68 }}
                >
                  {Array.from({ length: count }, (_, i) => (
                    <option key={i} value={i}>
                      {String(i).padStart(2, "0")}
                    </option>
                  ))}
                </select>
                <span style={{ color: "#8aa0b8", fontSize: "0.85rem" }}>{label}</span>
              </label>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
            {dialSeconds !== savedSeconds && dialSeconds > 0 && (
              <button
                className="m-btn m-btn-primary"
                onClick={() => saveField({ feed_alert_seconds: dialSeconds })}
              >
                Save
              </button>
            )}
            {savedSeconds > 0 && (
              <button
                className="m-btn m-btn-neutral"
                onClick={() => saveField({ feed_alert_seconds: null })}
              >
                Turn off
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
