import * as React from "react";
import { useDebounce } from "../../hooks/useDebounce";

const rgb = (c) => `rgb(${(c ?? [255, 255, 255]).join(",")})`;

// The current railroad stop, with a Change button that opens a search of
// every station, like the subway's station picker.
export default function RailroadCurrentStop({ station, stations, lines, onPick }) {
  const colors = React.useMemo(
    () => Object.fromEntries((lines ?? []).map((l) => [l.name, l.color])),
    [lines]
  );
  const lineColor = (name) => rgb(colors[name]);
  const [open, setOpen] = React.useState(false);
  const [search, setSearch] = React.useState("");
  const q = useDebounce(search, 200).trim().toLowerCase();

  const filtered = React.useMemo(() => {
    const all = stations ?? [];
    return q ? all.filter((s) => s.name.toLowerCase().includes(q)) : all;
  }, [stations, q]);

  const choose = (s) => {
    if (s.id === station?.id) return;
    setOpen(false);
    setSearch("");
    onPick(s.id);
  };

  return (
    <div className="m-card" style={{ marginBottom: 14 }}>
      <div className="m-card-title">Current Stop</div>
      <div
        style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          <div
            style={{
              fontSize: "1.05rem",
              fontWeight: 700,
              color: "#d4dfe8",
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
            }}
          >
            {station?.name ?? "—"}
          </div>
          {station?.lines?.length > 0 && (
            <div style={{ display: "flex", gap: 6, marginTop: 8, flexWrap: "wrap" }}>
              {station.lines.map((l) => (
                <span
                  key={l}
                  style={{
                    background: lineColor(l),
                    color: "#fff",
                    borderRadius: 999,
                    padding: "2px 10px",
                    fontSize: "0.72rem",
                    fontWeight: 700,
                  }}
                >
                  {l}
                </span>
              ))}
            </div>
          )}
        </div>
        <button
          className="m-btn m-btn-neutral"
          style={{ fontSize: "0.8rem", padding: "6px 14px", height: "auto", flex: "none" }}
          onClick={() => setOpen((o) => !o)}
        >
          {open ? "Close" : "Change"}
        </button>
      </div>

      {open && (
        <div style={{ marginTop: 12 }}>
          <input
            className="m-input"
            type="text"
            placeholder="Search stations…"
            value={search}
            autoFocus
            onChange={(e) => setSearch(e.target.value)}
            style={{ marginBottom: 8 }}
          />
          <div
            style={{
              maxHeight: 260,
              overflowY: "auto",
              border: "1px solid #1a2a40",
              borderRadius: 8,
            }}
          >
            {filtered.length === 0 && (
              <div style={{ padding: "10px 12px", color: "#5a7a9a", fontSize: "0.85rem" }}>
                No stations match
              </div>
            )}
            {filtered.map((s) => {
              const current = s.id === station?.id;
              return (
                <div
                  key={s.id}
                  onClick={() => choose(s)}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 8,
                    padding: "9px 12px",
                    cursor: current ? "default" : "pointer",
                    borderBottom: "1px solid #1a2a40",
                    background: current ? "#0a2a18" : "transparent",
                    color: current ? "#29d66e" : "#c8d8e8",
                    fontSize: "0.88rem",
                  }}
                >
                  <span>{s.name}</span>
                  <span style={{ display: "flex", gap: 4, alignItems: "center" }}>
                    {s.lines.map((l) => (
                      <span
                        key={l}
                        title={l}
                        style={{
                          width: 8,
                          height: 8,
                          borderRadius: "50%",
                          background: lineColor(l),
                        }}
                      />
                    ))}
                    {current && (
                      <span style={{ fontSize: "0.75rem", fontWeight: 700, marginLeft: 4 }}>
                        ACTIVE
                      </span>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
