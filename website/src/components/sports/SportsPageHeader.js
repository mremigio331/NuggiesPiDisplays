import React from "react";
import SwitchDisplayButton from "../shared/SwitchDisplayButton";

// Leagues — sorted alphabetically by label at render
const SPORT_OPTIONS = [
  { key: "mlb", label: "MLB" },
  { key: "nba", label: "NBA" },
  { key: "wnba", label: "WNBA" },
  { key: "nfl", label: "NFL" },
  { key: "ncaaf", label: "NCAA Football" },
  { key: "nhl", label: "NHL" },
  { key: "pwhl", label: "PWHL" },
  { key: "nwsl", label: "NWSL" },
  { key: "epl", label: "Premier League" },
  { key: "laliga", label: "La Liga" },
  { key: "bundesliga", label: "Bundesliga" },
];

export default function SportsPageHeader({ sport, isPending, onSportChange, onOpenSettings }) {
  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        marginBottom: 8,
      }}
    >
      <select
        value={sport}
        disabled={isPending}
        onChange={(e) => onSportChange(e.target.value)}
        style={{
          background: "#1a1a1a",
          color: "#fff",
          border: "1px solid #444",
          borderRadius: 6,
          padding: "5px 10px",
          fontSize: "0.9rem",
          fontWeight: 700,
          cursor: "pointer",
        }}
      >
        {/* Favorites is a cross-league feed, pinned to the top; real leagues
            follow alphabetically. */}
        <option value="favorites">⭐ Favorites</option>
        {[...SPORT_OPTIONS]
          .sort((a, b) => a.label.localeCompare(b.label))
          .map(({ key, label }) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
      </select>

      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <SwitchDisplayButton mode="sports" />
        <button
          className="m-btn m-btn-neutral"
          style={{ padding: "4px 10px", fontSize: "0.8rem" }}
          onClick={onOpenSettings}
        >
          Settings
        </button>
      </div>
    </div>
  );
}
