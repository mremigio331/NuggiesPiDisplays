import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import KeyCard from "./KeyCard";
import {
  getSoundTransitRouteStops,
  getSoundTransitRoutes,
  setSoundTransitStops,
  testSoundTransitKey,
  updateSoundTransitSettings,
} from "../../services/API";
import { TRANSIT_KEY, errorText } from "../../hooks/useTransit";
import { useNotify } from "../../hooks/useNotify";

const DIRS = { N: "Northbound", S: "Southbound", E: "Eastbound", W: "Westbound" };

export default function SoundTransitSettings({ sound }) {
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const hasKey = Boolean(sound.has_key);
  const [routeId, setRouteId] = React.useState("");
  const [cycleTime, setCycleTime] = React.useState(sound.cycle_time);
  React.useEffect(() => setCycleTime(sound.cycle_time), [sound.cycle_time]);

  const routes = useQuery({
    queryKey: ["soundTransitRoutes"],
    queryFn: getSoundTransitRoutes,
    enabled: hasKey,
    staleTime: 3600000,
    retry: false,
  });
  const stops = useQuery({
    queryKey: ["soundTransitStops", routeId],
    queryFn: () => getSoundTransitRouteStops(routeId),
    enabled: hasKey && Boolean(routeId),
    staleTime: 3600000,
    retry: false,
  });

  const apply = async (fn) => {
    const id = start();
    try {
      qc.setQueryData(TRANSIT_KEY, await fn());
      ok(id);
    } catch (err) {
      fail(id, new Error(errorText(err)));
    }
  };

  const saveKey = async (key) => {
    qc.setQueryData(TRANSIT_KEY, await updateSoundTransitSettings({ api_key: key }));
    qc.removeQueries({ queryKey: ["soundTransitRoutes"] });
  };

  const savedIds = new Set(sound.stops.map((s) => s.id));
  const route = (routes.data ?? []).find((r) => r.id === routeId);
  const addStop = (s) => {
    const dir = DIRS[s.direction] ? ` (${DIRS[s.direction]})` : "";
    const name = `${s.name}${dir}`.slice(0, 60);
    apply(() => setSoundTransitStops([...sound.stops, { id: s.id, name }]));
  };
  const removeStop = (id) =>
    apply(() => setSoundTransitStops(sound.stops.filter((s) => s.id !== id)));

  return (
    <>
      <KeyCard
        title="Sound Transit API key"
        label="API key"
        hasKey={hasKey}
        hint={sound.key_hint}
        help={
          <>
            Free from Sound Transit's{" "}
            <a
              href="https://www.soundtransit.org/help-contacts/business-information/open-transit-data-otd"
              target="_blank"
              rel="noopener noreferrer"
            >
              Open Transit Data
            </a>{" "}
            page. It is saved on this display only.
          </>
        }
        onSave={saveKey}
        onTest={testSoundTransitKey}
      />

      {hasKey && (
        <>
          <div className="m-card">
            <div className="m-card-title">Stations</div>
            {sound.stops.length === 0 && (
              <div className="m-form-desc">No stations yet. Add one below.</div>
            )}
            {sound.stops.map((s) => (
              <div key={s.id} className="m-toggle-row">
                <div className="m-toggle-label">{s.name}</div>
                <button className="m-btn m-btn-danger" onClick={() => removeStop(s.id)}>
                  Remove
                </button>
              </div>
            ))}
          </div>

          <div className="m-card">
            <div className="m-card-title">Add a station</div>
            {routes.isError && <div style={{ color: "#e05050" }}>{errorText(routes.error)}</div>}
            <select
              className="m-select"
              value={routeId}
              onChange={(e) => setRouteId(e.target.value)}
              style={{ marginBottom: 10 }}
            >
              <option value="">{routes.isLoading ? "Loading lines…" : "Pick a line"}</option>
              {(routes.data ?? []).map((r) => (
                <option key={r.id} value={r.id}>
                  {r.rail ? "🚆" : "🚌"} {r.name}
                  {r.long_name && r.long_name !== r.name ? ` · ${r.long_name}` : ""}
                </option>
              ))}
            </select>
            {route && stops.isLoading && <div className="m-form-desc">Loading stations…</div>}
            {(stops.data ?? []).map((s) => (
              <div key={s.id} className="m-toggle-row">
                <div>
                  <div className="m-toggle-label">{s.name}</div>
                  {DIRS[s.direction] && <div className="m-toggle-val">{DIRS[s.direction]}</div>}
                </div>
                <button
                  className="m-btn m-btn-primary"
                  disabled={savedIds.has(s.id)}
                  onClick={() => addStop(s)}
                >
                  {savedIds.has(s.id) ? "Added" : "Add"}
                </button>
              </div>
            ))}
          </div>

          <div className="m-card">
            <div className="m-card-title">Display Options</div>
            <div className="m-toggle-row">
              <div className="m-toggle-label">Cycle through stations</div>
              <label className="m-switch">
                <input
                  type="checkbox"
                  checked={sound.cycle}
                  onChange={(e) =>
                    apply(() => updateSoundTransitSettings({ cycle: e.target.checked }))
                  }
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
                {String(cycleTime) !== String(sound.cycle_time) && (
                  <button
                    className="m-btn m-btn-primary"
                    onClick={() =>
                      apply(() =>
                        updateSoundTransitSettings({
                          cycle_time: String(parseInt(cycleTime, 10)),
                        })
                      )
                    }
                  >
                    Save
                  </button>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </>
  );
}
