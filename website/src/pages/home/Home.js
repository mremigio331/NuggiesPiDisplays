import * as React from "react";
import { useNavigate } from "react-router-dom";
import { useSystemStatus } from "../../hooks/useSystemStatus";
import { NAV_ITEMS, useNavFavorites } from "../../navigation/navItems";

// Home: one tile per page. Tap a tile to open it; tap its star to pin it to
// the bottom bar on this phone.
export default function Home() {
  const navigate = useNavigate();
  const { data: status } = useSystemStatus();
  const { isFavorite, toggle } = useNavFavorites();
  const running = status?.running ?? false;
  const mode = status?.active_display ?? null;
  const cycling = Boolean(status?.cycle_name);

  const isOn = (key) => (key === "cycle" ? cycling : running && mode === key);

  return (
    <div>
      <div className="m-section-title">Home</div>
      <div className="m-section-sub">Tap ☆ to add a page to the bottom bar</div>
      <div className="m-section-sub">Saved in this browser, not shared with other devices</div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))",
          gap: 10,
        }}
      >
        {NAV_ITEMS.map(({ key, label, icon, path }) => {
          const fav = isFavorite(key);
          const on = isOn(key);
          return (
            <div
              key={key}
              className="m-card"
              role="link"
              tabIndex={0}
              onClick={() => navigate(path)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && navigate(path)}
              style={{
                position: "relative",
                margin: 0,
                cursor: "pointer",
                textAlign: "center",
                padding: "18px 8px 14px",
                ...(on ? { borderColor: "#2a5a8a" } : {}),
              }}
            >
              <button
                aria-label={
                  fav ? `Remove ${label} from the bottom bar` : `Add ${label} to the bottom bar`
                }
                aria-pressed={fav}
                onClick={(e) => {
                  e.stopPropagation();
                  toggle(key);
                }}
                style={{
                  position: "absolute",
                  top: 4,
                  right: 4,
                  background: "none",
                  border: "none",
                  fontSize: "1.2rem",
                  lineHeight: 1,
                  padding: 6,
                  cursor: "pointer",
                  color: fav ? "#f0c000" : "#5a7a9a",
                }}
              >
                {fav ? "★" : "☆"}
              </button>
              <div style={{ fontSize: "1.8rem", lineHeight: 1 }}>{icon}</div>
              <div style={{ marginTop: 8, fontWeight: 700, color: "#c0d0e0" }}>{label}</div>
              {on && (
                <div style={{ marginTop: 4, fontSize: "0.65rem", color: "#4a9fe8" }}>
                  {key === "cycle" ? "RUNNING" : "ON NOW"}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
