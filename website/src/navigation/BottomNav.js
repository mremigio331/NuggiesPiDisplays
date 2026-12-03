import React from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useTimers } from "../hooks/useTimers";
import { HOME_ITEM, NAV_ITEMS, useNavFavorites } from "./navItems";
import "./BottomNav.css";

export default function BottomNav() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { favorites } = useNavFavorites();

  // Home first, then this phone's favorites in the order they were starred.
  const tabs = [HOME_ITEM, ...favorites.map((k) => NAV_ITEMS.find((i) => i.key === k))];

  const isActive = (path) => (path === "/" ? pathname === "/" : pathname.startsWith(path));

  // Timers live on the Clock page, so the Clock tab flags a done timer.
  const { data: timers } = useTimers();
  const doneCount = (timers?.timers ?? []).filter((t) => t.done).length;

  // Keep the open page's tab in view when the bar scrolls sideways.
  const activeRef = React.useRef(null);
  React.useEffect(() => {
    activeRef.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [pathname, favorites.length]);

  return (
    <nav className="bottom-nav" role="tablist">
      {tabs.map(({ label, icon, path }) => {
        const active = isActive(path);
        const timerDone = path === "/clock" && doneCount > 0;
        return (
          <button
            key={path}
            ref={active ? activeRef : undefined}
            role="tab"
            aria-label={timerDone ? `${label} — timer done` : label}
            aria-selected={active}
            className={`bottom-nav-tab${active ? " active" : ""}${timerDone ? " timer-done" : ""}`}
            onClick={() => navigate(path)}
          >
            {active && <span className="active-pip" />}
            {timerDone && (
              <span className="timer-done-badge">{doneCount > 1 ? doneCount : ""}</span>
            )}
            <span className="tab-icon">{timerDone ? "⏰" : icon}</span>
            <span className="tab-label">{timerDone ? "Time's up" : label}</span>
          </button>
        );
      })}
    </nav>
  );
}
