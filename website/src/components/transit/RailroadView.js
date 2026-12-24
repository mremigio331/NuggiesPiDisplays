import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import RailroadMap from "./RailroadMap";
import RailroadCurrentStop from "./RailroadCurrentStop";
import { getRailroadLines, getRailroadStations, setRailroadCurrent } from "../../services/API";
import { TRANSIT_KEY, errorText, useRailroadNext } from "../../hooks/useTransit";
import { useNotify } from "../../hooks/useNotify";

const statusText = (status, label) =>
  ({
    no_station: "Pick a station in Settings.",
    unreachable: `Could not reach ${label}. Retrying…`,
  })[status] ?? "No data.";

const LATE = /late|delay|cancel/i;

const timeText = (t) => {
  if (t.arrival_minutes === 0) return "Now";
  if (t.arrival_minutes < 60) return `${t.arrival_minutes}m`;
  return t.departure_time;
};

// One page for both MTA railroads. `railroad` comes from ./railroads.js and
// `settings` is that railroad's part of the Transit settings.
export default function RailroadView({ railroad, settings }) {
  const rr = railroad.key;
  const qc = useQueryClient();
  const { data, isLoading } = useRailroadNext(rr);
  const { start, ok, fail } = useNotify();
  const [showMap, setShowMap] = React.useState(true);

  const all = useQuery({
    queryKey: ["railroadStations", rr],
    queryFn: () => getRailroadStations(rr),
    staleTime: Infinity,
  });
  const lines = useQuery({
    queryKey: ["railroadLines", rr],
    queryFn: () => getRailroadLines(rr),
    staleTime: Infinity,
  });
  const current = (all.data ?? []).find((s) => s.id === settings.current_station);
  const [center, setCenter] = React.useState(railroad.center);
  React.useEffect(() => {
    if (current) setCenter({ lat: current.lat, lon: current.lon });
  }, [current?.id]);

  const pick = async (id) => {
    const note = start(`Changing to ${(all.data ?? []).find((s) => s.id === id)?.name ?? id}…`);
    try {
      qc.setQueryData(TRANSIT_KEY, await setRailroadCurrent(rr, id));
      qc.invalidateQueries({ queryKey: ["railroadNext", rr] });
      ok(note, "Display updated.");
    } catch (err) {
      fail(note, new Error(errorText(err)));
    }
  };

  return (
    <div>
      <RailroadCurrentStop station={current} stations={all.data} lines={lines.data} onPick={pick} />
      <div className="m-card">
        <div className="m-card-title">Next Trains</div>
        {isLoading ? (
          <div className="m-form-desc">Loading…</div>
        ) : data?.status !== "ok" ? (
          <div style={{ color: "#e05050" }}>{statusText(data?.status, railroad.label)}</div>
        ) : !data.trains.length ? (
          <div className="m-form-desc">No trains leaving soon.</div>
        ) : (
          data.trains.map((t, i) => (
            <div key={i} className="m-train-card">
              <div
                className="m-train-logo"
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  background: `rgb(${t.color.join(",")})`,
                  borderRadius: "50%",
                  fontSize: "0.8rem",
                  fontWeight: 700,
                  color: "#000",
                }}
              >
                {t.route_name?.[0] ?? ""}
              </div>
              <div style={{ flex: 1 }}>
                <div className="m-train-dest">{t.destination}</div>
                <div className="m-train-dir">
                  {t.route_name} · {t.departure_time}
                  {t.track ? ` · Track ${t.track}` : ""}
                  {t.status && (
                    <span style={{ color: LATE.test(t.status) ? "#e05050" : undefined }}>
                      {" "}
                      · {t.status}
                    </span>
                  )}
                </div>
              </div>
              <div className="m-train-time waiting">{timeText(t)}</div>
            </div>
          ))
        )}
      </div>

      <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
        <button className="m-map-toggle" style={{ flex: 1 }} onClick={() => setShowMap((s) => !s)}>
          {showMap ? "▲ Hide Map" : "▼ Show Map"}
        </button>
        {showMap && (
          <button
            className="m-map-toggle"
            style={{ flex: "0 0 auto", width: 120 }}
            disabled={!current}
            onClick={() => current && setCenter({ lat: current.lat, lon: current.lon })}
          >
            📍 Center Map
          </button>
        )}
      </div>
      {showMap && (
        <div className="m-card" style={{ padding: 0, overflow: "hidden" }}>
          <RailroadMap
            stations={all.data}
            lines={lines.data}
            currentId={settings.current_station}
            center={center}
            onPick={pick}
          />
        </div>
      )}
    </div>
  );
}
