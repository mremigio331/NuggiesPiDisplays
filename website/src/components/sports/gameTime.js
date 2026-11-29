import React from "react";

/** Kickoff time in the viewer's local zone (e.g. "7:30 PM"), falling back to ESPN's text. */
export function gameStartLabel(game) {
  if (game.game_date) {
    const dt = new Date(game.game_date);
    if (!isNaN(dt)) {
      const time = dt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
      const sameDay = dt.toDateString() === new Date().toDateString();
      return sameDay
        ? time
        : `${dt.toLocaleDateString([], { month: "short", day: "numeric" })}, ${time}`;
    }
  }
  return game.status_detail || "";
}

export function EspnLink({ game }) {
  if (!game.espn_url) return null;
  return (
    <a
      href={game.espn_url}
      target="_blank"
      rel="noopener noreferrer"
      style={{ fontSize: "0.7rem", color: "#2196f3", textDecoration: "none" }}
    >
      ESPN ↗
    </a>
  );
}
