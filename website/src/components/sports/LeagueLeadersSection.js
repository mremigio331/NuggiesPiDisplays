import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getLeagueLeaderOptions, updateLeagueLeaderSettings } from "../../services/API";
import { useNotify } from "../../hooks/useNotify";

const KEY = ["leagueLeaderOptions"];

// Season leader boards (top teams and players) for NFL, MLB, NBA and NHL.
// On by default. One board shows between games, 8 s each.
export default function LeagueLeadersSection({ sport }) {
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const { data } = useQuery({ queryKey: KEY, queryFn: getLeagueLeaderOptions, staleTime: 60000 });
  const league = data?.[sport];
  if (!league) return null;
  const s = league.settings;
  const off = new Set(s.disabled);

  const save = async (body) => {
    const id = start();
    try {
      const next = await updateLeagueLeaderSettings({ sport, ...body });
      qc.setQueryData(KEY, (old) => ({ ...old, [sport]: { ...old[sport], settings: next } }));
      qc.invalidateQueries({ queryKey: ["sportsSettings"] });
      ok(id);
    } catch (err) {
      fail(id, new Error(err?.response?.data?.detail ?? err.message));
    }
  };

  const toggleBoard = (key, on) =>
    save({ disabled: on ? s.disabled.filter((k) => k !== key) : [...s.disabled, key] });

  const group = (kind, title) => (
    <>
      <div style={{ color: "#888", fontSize: "0.72rem", margin: "10px 0 4px" }}>{title}</div>
      {league.boards
        .filter((b) => b.kind === kind)
        .map((b) => (
          <div key={b.key} className="m-toggle-row">
            <div className="m-toggle-label">{b.title}</div>
            <label className="m-switch">
              <input
                type="checkbox"
                checked={!off.has(b.key)}
                onChange={(e) => toggleBoard(b.key, e.target.checked)}
              />
              <span className="m-switch-slider" />
            </label>
          </div>
        ))}
    </>
  );

  return (
    <div className="m-card">
      <div className="m-card-title">
        League Leaders
        <span style={{ color: "#777", fontWeight: 400, fontSize: "0.75rem" }}>
          {" "}
          · {league.label}
        </span>
      </div>
      <div style={{ color: "#888", fontSize: "0.75rem", marginBottom: 8 }}>
        Season leaders show between games, one board every 8 seconds. With no games, they show on
        their own.
      </div>
      <div className="m-toggle-row">
        <div className="m-toggle-label">Show league leaders</div>
        <label className="m-switch">
          <input
            type="checkbox"
            checked={s.enabled}
            onChange={(e) => save({ enabled: e.target.checked })}
          />
          <span className="m-switch-slider" />
        </label>
      </div>
      {s.enabled && (
        <>
          <div className="m-toggle-row">
            <div className="m-toggle-label">Rows per board</div>
            <div style={{ display: "flex", gap: 6 }}>
              {[3, 4].map((n) => (
                <button
                  key={n}
                  className={`m-btn ${s.rows === n ? "m-btn-active" : "m-btn-neutral"}`}
                  style={{ height: "auto", padding: "4px 12px" }}
                  onClick={() => s.rows !== n && save({ rows: n })}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>
          {group("team", "Team boards")}
          {group("player", "Player boards")}
        </>
      )}
    </div>
  );
}
