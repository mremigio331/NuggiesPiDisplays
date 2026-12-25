import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useDebounce } from "../../hooks/useDebounce";
import {
  getRailroadStations,
  setRailroadEnabled,
  setRailroadEnabledBulk,
  updateRailroadSettings,
} from "../../services/API";
import { TRANSIT_KEY, errorText } from "../../hooks/useTransit";
import { useNotify } from "../../hooks/useNotify";
import SelectAllButtons from "../mta/SelectAllButtons";

// Like the subway: every station is on by default, rotation picks one at
// random, and any station can be switched off here.
export default function RailroadSettings({ railroad, settings: north }) {
  const rr = railroad.key;
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const [cycleTime, setCycleTime] = React.useState(north.cycle_time);
  React.useEffect(() => setCycleTime(north.cycle_time), [north.cycle_time]);
  const [search, setSearch] = React.useState("");
  const q = useDebounce(search, 200).trim().toLowerCase();
  const [pending, setPending] = React.useState(new Set());

  const all = useQuery({
    queryKey: ["railroadStations", rr],
    queryFn: () => getRailroadStations(rr),
    staleTime: Infinity,
  });
  const enabled = React.useMemo(() => new Set(north.enabled ?? []), [north.enabled]);
  const filtered = React.useMemo(() => {
    const list = all.data ?? [];
    return q ? list.filter((s) => s.name.toLowerCase().includes(q)) : list;
  }, [all.data, q]);

  const apply = async (fn) => {
    const id = start();
    try {
      qc.setQueryData(TRANSIT_KEY, await fn());
      ok(id);
    } catch (err) {
      fail(id, new Error(errorText(err)));
    }
  };

  const toggle = async (s, on) => {
    if (pending.has(s.id)) return;
    setPending((p) => new Set([...p, s.id]));
    const id = start(`${on ? "Enabling" : "Disabling"} ${s.name}…`);
    try {
      qc.setQueryData(TRANSIT_KEY, await setRailroadEnabled(rr, s.id, on));
      ok(id, `${s.name} ${on ? "enabled" : "disabled"}`);
    } catch (err) {
      fail(id, new Error(errorText(err)));
    } finally {
      setPending((p) => {
        const n = new Set(p);
        n.delete(s.id);
        return n;
      });
    }
  };

  const [bulkBusy, setBulkBusy] = React.useState(false);
  const setMany = async (on) => {
    setBulkBusy(true);
    // No filter: every station. With one: only the stations shown.
    const ids = q ? filtered.map((s) => s.id) : undefined;
    await apply(() => setRailroadEnabledBulk(rr, on, ids));
    setBulkBusy(false);
  };

  return (
    <>
      <div className="m-card">
        <div className="m-card-title">Display Options</div>
        <div className="m-form-desc" style={{ marginBottom: 8 }}>
          Live times from the MTA. No key needed. Pick the current station on the {railroad.label}{" "}
          page.
        </div>
        <div className="m-toggle-row">
          <div className="m-toggle-label">Cycle through stations</div>
          <label className="m-switch">
            <input
              type="checkbox"
              checked={north.cycle}
              onChange={(e) => apply(() => updateRailroadSettings(rr, { cycle: e.target.checked }))}
            />
            <span className="m-switch-slider" />
          </label>
        </div>
        <div className="m-toggle-row">
          <div className="m-toggle-label">Seconds per station</div>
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
            {String(cycleTime) !== String(north.cycle_time) && (
              <button
                className="m-btn m-btn-primary"
                onClick={() =>
                  apply(() =>
                    updateRailroadSettings(rr, { cycle_time: String(parseInt(cycleTime, 10)) })
                  )
                }
              >
                Save
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="m-card">
        <div className="m-card-title">
          Stations in Rotation
          <span style={{ marginLeft: 8, fontWeight: 400, color: "#4a9fe8" }}>
            {enabled.size} active
          </span>
        </div>
        <div style={{ fontSize: "0.8rem", color: "#5a7a9a", marginBottom: 10 }}>
          A random station from this list shows when rotation is on.
        </div>
        {all.isError && <div style={{ color: "#e05050" }}>{errorText(all.error)}</div>}
        <input
          className="m-input"
          type="text"
          placeholder="Filter stations…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{ marginBottom: 8 }}
        />
        <SelectAllButtons
          shown={filtered.length}
          filtering={Boolean(q)}
          busy={bulkBusy}
          onSet={setMany}
        />
        <div
          style={{
            maxHeight: 320,
            overflowY: "auto",
            border: "1px solid #1a2a40",
            borderRadius: 8,
          }}
        >
          {filtered.map((s) => {
            const on = enabled.has(s.id);
            return (
              <div
                key={s.id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "9px 12px",
                  borderBottom: "1px solid #1a2a40",
                  background: on ? "#0a1a10" : "transparent",
                }}
              >
                <span style={{ fontSize: "0.87rem", color: on ? "#c8f0d8" : "#8a9ab0" }}>
                  {s.name}
                  <span style={{ marginLeft: 8, fontSize: "0.75rem", color: "#5a7a9a" }}>
                    {s.lines.join(" · ")}
                  </span>
                </span>
                {pending.has(s.id) ? (
                  <div className="m-spinner" style={{ width: 18, height: 18, borderWidth: 2 }} />
                ) : (
                  <label className="m-switch">
                    <input
                      type="checkbox"
                      checked={on}
                      onChange={(e) => toggle(s, e.target.checked)}
                    />
                    <span className="m-switch-slider" />
                  </label>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
}
