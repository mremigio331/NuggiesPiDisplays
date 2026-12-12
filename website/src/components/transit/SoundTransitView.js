import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import NeedsKey from "./NeedsKey";
import { setSoundTransitCurrent } from "../../services/API";
import { TRANSIT_KEY, useSoundTransitNext } from "../../hooks/useTransit";

const STATUS_TEXT = {
  no_stop: "Pick a station in Settings.",
  bad_key: "The API key was refused. Check it in Settings.",
  unreachable: "Could not reach Sound Transit. Retrying…",
};

export default function SoundTransitView({ sound }) {
  const qc = useQueryClient();
  const hasKey = Boolean(sound?.has_key);
  const { data, isLoading } = useSoundTransitNext(hasKey);

  if (!hasKey) return <NeedsKey what="Sound Transit API key" />;

  const pick = async (stopId) => {
    const next = await setSoundTransitCurrent(stopId);
    qc.setQueryData(TRANSIT_KEY, next);
    qc.invalidateQueries({ queryKey: ["soundTransitNext"] });
  };

  return (
    <div>
      {sound.stops.length > 1 && (
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
          {sound.stops.map((s) => (
            <button
              key={s.id}
              className={`m-btn ${s.id === sound.current_stop ? "m-btn-active" : "m-btn-neutral"}`}
              style={{ fontSize: "0.75rem", padding: "4px 10px", height: "auto" }}
              onClick={() => pick(s.id)}
            >
              {s.name}
            </button>
          ))}
        </div>
      )}
      <div className="m-card">
        <div className="m-card-title">{data?.stop_name || "Next Trains"}</div>
        {isLoading ? (
          <div className="m-form-desc">Loading…</div>
        ) : data?.status !== "ok" ? (
          <div style={{ color: "#e05050" }}>{STATUS_TEXT[data?.status] ?? "No data."}</div>
        ) : !data.trains.length ? (
          <div className="m-form-desc">No trains in the next 90 minutes.</div>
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
                  borderRadius: 6,
                  fontSize: "0.75rem",
                  fontWeight: 700,
                  color: "#fff",
                }}
              >
                {t.route}
              </div>
              <div style={{ flex: 1 }}>
                <div className="m-train-dest">{t.destination}</div>
                <div className="m-train-dir">
                  {t.route_name}
                  {t.realtime ? "" : " · scheduled"}
                </div>
              </div>
              <div className="m-train-time waiting">
                {t.arrival_minutes === 0 ? "Now" : `${t.arrival_minutes}m`}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
