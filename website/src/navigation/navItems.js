import * as React from "react";

// Every page the Home grid links to. The bottom bar shows Home plus the ones
// this phone has starred.
export const NAV_ITEMS = [
  { key: "clock", label: "Clock", icon: "🕐", path: "/clock" },
  { key: "flight", label: "Flights", icon: "✈", path: "/flight" },
  { key: "mta", label: "Transit", icon: "🚆", path: "/mta" },
  { key: "sports", label: "Sports", icon: "🏀", path: "/sports" },
  { key: "stocks", label: "Stocks", icon: "📈", path: "/stocks" },
  { key: "text", label: "Text", icon: "💬", path: "/text" },
  { key: "weather", label: "Weather", icon: "🌤", path: "/weather" },
  { key: "baby", label: "Baby", icon: "👶", path: "/baby" },
  { key: "device", label: "Device Info", icon: "ℹ️", path: "/device" },
  { key: "cycle", label: "Cycle", icon: "🔁", path: "/cycle" },
];

export const HOME_ITEM = { key: "home", label: "Home", icon: "🏠", path: "/" };

// Favorites are a per-phone choice, so they live in this browser's storage,
// not in the device settings. Order is the order they were starred.
const STORAGE_KEY = "nuggies.navFavorites";
const CHANGE_EVENT = "nuggies:nav-favorites";
const VALID = new Set(NAV_ITEMS.map((i) => i.key));

function load() {
  try {
    const raw = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(raw) ? raw.filter((k) => VALID.has(k)) : [];
  } catch {
    return []; // storage blocked (private mode) or bad JSON: no favorites
  }
}

function save(keys) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(keys));
  } catch {
    // Storage blocked: the change still applies until the page reloads.
  }
  window.dispatchEvent(new CustomEvent(CHANGE_EVENT, { detail: keys }));
}

// Shared by the Home grid and the bottom bar; a change in one shows in the
// other right away (and in other tabs via the storage event).
export function useNavFavorites() {
  const [favorites, setFavorites] = React.useState(load);

  React.useEffect(() => {
    const onChange = (e) => setFavorites(e.detail ?? load());
    const onStorage = (e) => e.key === STORAGE_KEY && setFavorites(load());
    window.addEventListener(CHANGE_EVENT, onChange);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(CHANGE_EVENT, onChange);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const toggle = React.useCallback((key) => {
    const current = load();
    save(current.includes(key) ? current.filter((k) => k !== key) : [...current, key]);
  }, []);

  return { favorites, toggle, isFavorite: (key) => favorites.includes(key) };
}
