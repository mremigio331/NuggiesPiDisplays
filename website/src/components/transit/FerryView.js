import * as React from "react";
import FerryMap, { statusColor } from "./FerryMap";
import NeedsKey from "./NeedsKey";
import {
  errorText,
  useFerrySailings,
  useFerryTerminals,
  useFerryVessels,
} from "../../hooks/useTransit";

function Sailings({ terminal, enabled }) {
  const { data, isLoading, isError, error } = useFerrySailings(terminal?.id, enabled);
  if (!terminal) return null;
  return (
    <div className="m-card">
      <div className="m-card-title">Next sailings · {terminal.name}</div>
      {!terminal.has_space ? (
        <div className="m-form-desc">WSF has no space data for this terminal.</div>
      ) : isLoading ? (
        <div className="m-form-desc">Loading…</div>
      ) : isError ? (
        <div style={{ color: "#e05050" }}>{errorText(error)}</div>
      ) : !data?.length ? (
        <div className="m-form-desc">No more sailings today.</div>
      ) : (
        data.map((s, i) => (
          <div key={i} className="m-status-row" style={{ display: "flex", gap: 10 }}>
            <div style={{ width: 52, fontWeight: 600 }}>{s.time}</div>
            <div style={{ flex: 1 }}>
              {s.destination}
              <div className="m-form-desc">{s.boat}</div>
            </div>
            <div
              style={{
                fontWeight: 700,
                color: s.cancelled ? "#e8453c" : `rgb(${s.color.join(",")})`,
              }}
            >
              {s.cancelled ? "Cancelled" : s.spaces != null ? `${s.spaces} cars` : ""}
            </div>
          </div>
        ))
      )}
    </div>
  );
}

export default function FerryView({ ferry }) {
  const hasKey = Boolean(ferry?.has_key);
  const vessels = useFerryVessels(hasKey);
  const terminals = useFerryTerminals(hasKey);
  const [selected, setSelected] = React.useState(null);
  const [terminalId, setTerminalId] = React.useState(null);

  if (!hasKey) return <NeedsKey what="WSDOT access code" />;

  const boats = vessels.data ?? [];
  const terminal = (terminals.data ?? []).find((t) => t.id === terminalId);
  const err = vessels.error || terminals.error;

  return (
    <div>
      {err && (
        <div className="m-card" style={{ color: "#e05050" }}>
          {errorText(err)}
        </div>
      )}
      <div className="m-card" style={{ padding: 0, overflow: "hidden" }}>
        <FerryMap
          vessels={boats}
          terminals={terminals.data}
          selected={selected}
          onSelect={setSelected}
          onTerminal={setTerminalId}
        />
      </div>
      <div className="m-form-desc" style={{ margin: "-4px 0 10px" }}>
        Tap a boat for details, or a blue terminal dot for its next sailings.
      </div>

      <Sailings terminal={terminal} enabled={hasKey} />

      <div className="m-card">
        <div className="m-card-title">
          Boats
          <span style={{ marginLeft: 8, fontWeight: 400, color: "#4a9fe8" }}>
            {boats.filter((b) => b.in_service).length} in service
          </span>
        </div>
        {vessels.isLoading && <div className="m-form-desc">Loading…</div>}
        {boats.map((b) => (
          <button
            key={b.id}
            onClick={() => setSelected(b.id)}
            className="m-status-row"
            style={{
              display: "flex",
              width: "100%",
              gap: 10,
              alignItems: "center",
              background: selected === b.id ? "#1a2a40" : "none",
              border: "none",
              color: "inherit",
              textAlign: "left",
              cursor: "pointer",
              padding: "6px 4px",
            }}
          >
            <span
              style={{
                width: 10,
                height: 10,
                borderRadius: "50%",
                background: statusColor(b),
                flex: "none",
              }}
            />
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 600 }}>{b.name}</div>
              <div className="m-form-desc">
                {b.in_service ? `${b.from || "?"} → ${b.to || "?"}` : "Out of service"}
              </div>
            </div>
            <div style={{ fontSize: "0.8rem", color: statusColor(b), textAlign: "right" }}>
              {b.in_service
                ? b.at_dock
                  ? `Departs ${b.departs || "—"}`
                  : b.eta
                    ? `ETA ${b.eta}`
                    : "Underway"
                : ""}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
