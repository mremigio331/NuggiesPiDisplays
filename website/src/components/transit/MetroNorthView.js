import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import MetroNorthMap from "./MetroNorthMap";
import MetroNorthCurrentStop from "./MetroNorthCurrentStop";
import {
  getMetroNorthLines,
  getMetroNorthStations,
  setMetroNorthCurrent,
} from "../../services/API";
import { TRANSIT_KEY, errorText, useMetroNorthNext } from "../../hooks/useTransit";
import { useNotify } from "../../hooks/useNotify";

const GRAND_CENTRAL = { lat: 40.752998, lon: -73.977056 };

const STATUS_TEXT = {
  no_station: "Pick a station in Settings.",
  unreachable: "Could not reach Metro-North. Retrying…",
};

const LATE = /late|delay|cancel/i;

const timeText = (t) => {
  if (t.arrival_minutes === 0) return "Now";
  if (t.arrival_minutes < 60) return `${t.arrival_minutes}m`;
  return t.departure_time;
};

export default function MetroNorthView({ north }) {
  const qc = useQueryClient();
  const { data, isLoading } = useMetroNorthNext();
  const { start, ok, fail } = useNotify();
  const [showMap, setShowMap] = React.useState(true);

  const all = useQuery({
    queryKey: ["metroNorthStations"],
    queryFn: getMetroNorthStations,
    staleTime: Infinity,
  });
  const lines = useQuery({
    queryKey: ["metroNorthLines"],
    queryFn: getMetroNorthLines,
    staleTime: Infinity,
  });
  const current = (all.data ?? []).find((s) => s.id === north.current_station);
  const [center, setCenter] = React.useState(GRAND_CENTRAL);
  React.useEffect(() => {
    if (current) setCenter({ lat: current.lat, lon: current.lon });
  }, [current?.id]);

  const pick = async (id) => {
    const note = start(`Changing to ${(all.data ?? []).find((s) => s.id === id)?.name ?? id}…`);
    try {
      qc.setQueryData(TRANSIT_KEY, await setMetroNorthCurrent(id));
      qc.invalidateQueries({ queryKey: ["metroNorthNext"] });
      ok(note, "Display updated.");
    } catch (err) {
      fail(note, new Error(errorText(err)));
    }
  };

  return (
    <div>
      <MetroNorthCurrentStop station={current} stations={all.data} onPick={pick} />
      <div className="m-card">
        <div className="m-card-title">Next Trains</div>
        {isLoading ? (
          <div className="m-form-desc">Loading…</div>
        ) : data?.status !== "ok" ? (
          <div style={{ color: "#e05050" }}>{STATUS_TEXT[data?.status] ?? "No data."}</div>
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
                {t.route}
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
          <MetroNorthMap
            stations={all.data}
            lines={lines.data}
            currentId={north.current_station}
            center={center}
            onPick={pick}
          />
        </div>
      )}
    </div>
  );
}
