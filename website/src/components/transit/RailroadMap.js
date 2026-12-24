import React, { useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const rgb = (c) => `rgb(${(c ?? [255, 255, 255]).join(",")})`;

// Every station of one railroad on a map, with each line drawn in its colour.
// Tapping a station opens a popup to show it on the display.
export default function RailroadMap({ stations, lines, currentId, center, onPick }) {
  const elRef = useRef(null);
  const mapRef = useRef(null);
  const layerRef = useRef(null);
  const pickRef = useRef(onPick);
  pickRef.current = onPick;

  // The map itself, made once.
  useEffect(() => {
    const map = L.map(elRef.current).setView([center.lat, center.lon], 13);
    L.tileLayer("https://{s}.google.com/vt/lyrs={type}&x={x}&y={y}&z={z}", {
      attribution: 'Map data &copy; <a href="https://www.google.com/maps">Google Maps</a>',
      maxZoom: 20,
      subdomains: ["mt0", "mt1", "mt2", "mt3"],
      type: "r",
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => map.remove();
  }, []);

  // Lines and stations, redrawn when the data or the current station changes.
  useEffect(() => {
    const layer = layerRef.current;
    if (!layer) return;
    layer.clearLayers();

    (lines ?? []).forEach((l) =>
      L.polyline(l.paths, { color: rgb(l.color), weight: 4, opacity: 0.8 })
        .bindTooltip(l.name, { sticky: true })
        .addTo(layer)
    );

    const roots = [];
    (stations ?? []).forEach((s) => {
      const current = s.id === currentId;
      const marker = L.circleMarker([s.lat, s.lon], {
        radius: current ? 9 : 6,
        color: current ? "#ffffff" : "#0b1424",
        weight: current ? 3 : 2,
        fillColor: rgb(s.color),
        fillOpacity: 1,
      }).addTo(layer);
      if (current) marker.bringToFront();

      const box = document.createElement("div");
      box.style.cssText = "display:inline-block;width:220px";
      const root = createRoot(box);
      roots.push(root);
      root.render(
        <div style={{ padding: "4px 0" }}>
          <div style={{ fontWeight: 700, fontSize: "0.95rem", color: "#16191f", marginBottom: 4 }}>
            {s.name}
          </div>
          <div style={{ fontSize: "0.8rem", color: "#555", marginBottom: 10 }}>
            {s.lines.join(" · ")}
          </div>
          <button
            disabled={current}
            onClick={() => {
              mapRef.current?.closePopup();
              pickRef.current(s.id);
            }}
            style={{
              width: "100%",
              padding: "8px 12px",
              background: current ? "#7a8899" : "#1a5fa8",
              color: "#fff",
              border: "none",
              borderRadius: 6,
              cursor: current ? "default" : "pointer",
              fontSize: "0.85rem",
              fontWeight: 600,
            }}
          >
            {current ? "On the display" : "Show on the display"}
          </button>
        </div>
      );
      marker.bindPopup(box, { autoClose: true, closeOnClick: true });
    });
    return () => setTimeout(() => roots.forEach((r) => r.unmount()));
  }, [stations, lines, currentId]);

  useEffect(() => {
    mapRef.current?.flyTo([center.lat, center.lon], 14, { duration: 1 });
  }, [center]);

  return <div ref={elRef} style={{ width: "100%", height: "500px", borderRadius: "8px" }} />;
}
