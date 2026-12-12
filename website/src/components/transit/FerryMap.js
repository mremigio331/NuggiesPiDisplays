import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { TILE_URL, TILE_ATTRIBUTION } from "../flight/FlightMap";

// WSF data comes from an outside API, so every string is escaped before it
// goes into popup HTML.
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );

const PUGET_SOUND = [47.75, -122.6];

// A ferry seen from above, bow up; rotated by the boat's heading.
const BOAT_PATH = "M12 2 L16 7 L16 19 Q12 22 8 19 L8 7 Z";

export const statusColor = (b) => (!b.in_service ? "#e8453c" : b.at_dock ? "#ed8428" : "#2ecc71");

function boatIcon(b, selected) {
  const size = selected ? 30 : 24;
  const rot = Number.isFinite(b.heading) ? b.heading : 0;
  return L.divIcon({
    className: "",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -size / 2],
    html:
      `<svg viewBox="0 0 24 24" width="${size}" height="${size}" ` +
      `style="transform:rotate(${rot}deg);display:block">` +
      `<path d="${BOAT_PATH}" fill="${statusColor(b)}" stroke="${selected ? "#fff" : "#0d1626"}" stroke-width="1.2"/>` +
      `<rect x="10" y="9" width="4" height="6" fill="#fff" opacity="0.85"/></svg>`,
  });
}

const row = (k, v) =>
  v ? `<tr><td style="color:#666;padding-right:8px">${esc(k)}</td><td>${esc(v)}</td></tr>` : "";

function boatPopup(b) {
  const route = b.from && b.to ? `${b.from} → ${b.to}` : b.from || b.to;
  return (
    `<div style="min-width:180px;font-size:0.8rem;color:#16191f">` +
    `<div style="font-weight:700;font-size:1rem">${esc(b.name)}</div>` +
    `<div style="color:${statusColor(b)};font-weight:600;margin-bottom:4px">${esc(b.status)}</div>` +
    `<table>` +
    row("Route", route) +
    row("Speed", b.speed != null && !b.at_dock ? `${b.speed} knots` : "") +
    row("Arrives", b.eta) +
    row(b.at_dock ? "Departs" : "Left at", b.departs) +
    `</table></div>`
  );
}

export default function FerryMap({ vessels, terminals, selected, onSelect, onTerminal }) {
  const elRef = useRef(null);
  const mapRef = useRef(null);
  const boatsRef = useRef(new Map());
  const termsRef = useRef([]);
  const fittedRef = useRef(false);
  const cbRef = useRef({ onSelect, onTerminal });
  cbRef.current = { onSelect, onTerminal };

  useEffect(() => {
    const map = L.map(elRef.current, { zoomControl: true }).setView(PUGET_SOUND, 9);
    L.tileLayer(TILE_URL, { attribution: TILE_ATTRIBUTION, maxZoom: 18 }).addTo(map);
    mapRef.current = map;
    const boats = boatsRef.current;
    return () => {
      boats.clear();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Terminals: small pins, drawn under the boats.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    termsRef.current.forEach((m) => m.remove());
    termsRef.current = (terminals ?? [])
      .filter((t) => t.lat != null && t.lon != null)
      .map((t) =>
        L.circleMarker([t.lat, t.lon], {
          radius: 5,
          color: "#ffffff",
          weight: 1.5,
          fillColor: "#1a5fa8",
          fillOpacity: 1,
        })
          .bindTooltip(esc(t.name))
          .on("click", () => cbRef.current.onTerminal?.(t.id))
          .addTo(map)
      );
    const pts = termsRef.current.map((m) => m.getLatLng());
    if (pts.length && !fittedRef.current) {
      map.fitBounds(L.latLngBounds(pts), { padding: [20, 20] });
      fittedRef.current = true;
    }
  }, [terminals]);

  // Boats: move markers in place so an open popup stays open.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const boats = boatsRef.current;
    const seen = new Set();
    for (const b of vessels ?? []) {
      if (b.lat == null || b.lon == null) continue;
      seen.add(b.id);
      const icon = boatIcon(b, b.id === selected);
      let m = boats.get(b.id);
      if (m) {
        m.setLatLng([b.lat, b.lon]).setIcon(icon).setPopupContent(boatPopup(b));
      } else {
        m = L.marker([b.lat, b.lon], { icon, zIndexOffset: 500 })
          .bindPopup(boatPopup(b))
          .addTo(map);
        m.on("click", () => cbRef.current.onSelect?.(b.id));
        m.on("popupclose", () => cbRef.current.onSelect?.((cur) => (cur === b.id ? null : cur)));
        boats.set(b.id, m);
      }
    }
    for (const [id, m] of boats) {
      if (!seen.has(id)) {
        m.remove();
        boats.delete(id);
      }
    }
  }, [vessels, selected]);

  // Picking a boat from the list opens its popup.
  useEffect(() => {
    const m = selected != null && boatsRef.current.get(selected);
    if (m && !m.isPopupOpen()) {
      m.openPopup();
      mapRef.current?.panTo(m.getLatLng());
    }
  }, [selected]);

  return (
    <div
      ref={elRef}
      style={{ height: 360, width: "100%", borderRadius: 8, overflow: "hidden", zIndex: 0 }}
    />
  );
}
