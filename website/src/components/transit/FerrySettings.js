import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import KeyCard from "./KeyCard";
import { testFerryKey, updateFerrySettings } from "../../services/API";
import { TRANSIT_KEY, errorText, useFerryTerminals, useFerryVessels } from "../../hooks/useTransit";
import { useNotify } from "../../hooks/useNotify";

const VIEWS = [
  { key: "both", label: "Boats and terminals" },
  { key: "boat", label: "Boats only" },
  { key: "terminal", label: "Terminals only" },
];

function PickList({ title, desc, options, picked, onChange, note }) {
  const ids = new Set(picked.map((p) => p.id));
  const toggle = (opt) =>
    onChange(
      ids.has(opt.id)
        ? picked.filter((p) => p.id !== opt.id)
        : [...picked, { id: opt.id, name: opt.name }]
    );
  return (
    <div className="m-card">
      <div className="m-card-title">
        {title}
        <span style={{ marginLeft: 8, fontWeight: 400, color: "#4a9fe8" }}>
          {picked.length} picked
        </span>
      </div>
      <div className="m-form-desc" style={{ marginBottom: 8 }}>
        {desc}
      </div>
      {options.length > 0 && (
        <div className="m-btn-row" style={{ marginBottom: 8 }}>
          <button
            className="m-btn m-btn-neutral"
            disabled={picked.length === options.length}
            onClick={() => onChange(options.map((o) => ({ id: o.id, name: o.name })))}
          >
            All
          </button>
          <button
            className="m-btn m-btn-neutral"
            disabled={picked.length === 0}
            onClick={() => onChange([])}
          >
            None
          </button>
        </div>
      )}
      {options.map((opt) => (
        <div key={opt.id} className="m-toggle-row">
          <div>
            <div className="m-toggle-label">{opt.name}</div>
            {note?.(opt) && <div className="m-toggle-val">{note(opt)}</div>}
          </div>
          <label className="m-switch">
            <input type="checkbox" checked={ids.has(opt.id)} onChange={() => toggle(opt)} />
            <span className="m-switch-slider" />
          </label>
        </div>
      ))}
    </div>
  );
}

export default function FerrySettings({ ferry }) {
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const hasKey = Boolean(ferry.has_key);
  const vessels = useFerryVessels(hasKey);
  const terminals = useFerryTerminals(hasKey);
  const [cycleTime, setCycleTime] = React.useState(ferry.cycle_time);
  React.useEffect(() => setCycleTime(ferry.cycle_time), [ferry.cycle_time]);

  const save = async (body) => {
    const data = await updateFerrySettings(body);
    qc.setQueryData(TRANSIT_KEY, data);
    return data;
  };

  const saveNotify = async (body) => {
    const id = start();
    try {
      await save(body);
      ok(id);
    } catch (err) {
      fail(id, new Error(errorText(err)));
    }
  };

  const saveKey = async (code) => {
    await save({ access_code: code });
    qc.removeQueries({ queryKey: ["ferryVessels"] });
    qc.removeQueries({ queryKey: ["ferryTerminals"] });
  };

  return (
    <>
      <KeyCard
        title="WSDOT access code"
        label="Access code"
        hasKey={hasKey}
        hint={ferry.key_hint}
        help={
          <>
            Free from{" "}
            <a href="https://wsdot.wa.gov/traffic/api/" target="_blank" rel="noopener noreferrer">
              wsdot.wa.gov/traffic/api
            </a>
            . It is saved on this display only.
          </>
        }
        onSave={saveKey}
        onTest={testFerryKey}
      />

      {hasKey && (
        <>
          <div className="m-card">
            <div className="m-card-title">Display Options</div>
            <div className="m-toggle-row">
              <div className="m-toggle-label">Show</div>
              <select
                className="m-select"
                style={{ width: "auto" }}
                value={ferry.view}
                onChange={(e) => saveNotify({ view: e.target.value })}
              >
                {VIEWS.map((v) => (
                  <option key={v.key} value={v.key}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="m-toggle-row">
              <div>
                <div className="m-toggle-label">Cycle through picks</div>
                <div className="m-toggle-val">{ferry.playlist.length} in rotation</div>
              </div>
              <label className="m-switch">
                <input
                  type="checkbox"
                  checked={ferry.cycle}
                  onChange={(e) => saveNotify({ cycle: e.target.checked })}
                />
                <span className="m-switch-slider" />
              </label>
            </div>
            <div className="m-toggle-row">
              <div className="m-toggle-label">Seconds per screen</div>
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  className="m-input"
                  type="number"
                  min="5"
                  max="3600"
                  value={cycleTime}
                  onChange={(e) => setCycleTime(e.target.value)}
                  style={{ width: 80 }}
                />
                {String(cycleTime) !== String(ferry.cycle_time) && (
                  <button
                    className="m-btn m-btn-primary"
                    onClick={() => saveNotify({ cycle_time: String(parseInt(cycleTime, 10)) })}
                  >
                    Save
                  </button>
                )}
              </div>
            </div>
          </div>

          {ferry.view !== "terminal" && (
            <PickList
              title="Boats"
              desc="The boat screen shows where it is going, its speed and its arrival time."
              options={vessels.data ?? []}
              picked={ferry.boats}
              onChange={(boats) => saveNotify({ boats })}
              note={(b) => (b.in_service ? `${b.from} → ${b.to}` : "Out of service")}
            />
          )}
          {ferry.view !== "boat" && (
            <PickList
              title="Terminals"
              desc="The terminal screen shows the next 2 sailings and drive-up spaces left."
              options={terminals.data ?? []}
              picked={ferry.terminals}
              onChange={(terms) => saveNotify({ terminals: terms })}
              note={(t) => (t.has_space ? "" : "No space data from WSF")}
            />
          )}
        </>
      )}
    </>
  );
}
