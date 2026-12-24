import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDebounce } from "../../hooks/useDebounce";
import { getClockTimezones, getSystemTimezone, setSystemTimezone } from "../../services/API";

// The device's own time zone. Changing it moves the Pi's clock, so baby log
// times, sports start times and schedules follow, and it becomes the clock's
// default zone.
export default function TimezoneSection() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["systemTimezone"], queryFn: getSystemTimezone });
  const [open, setOpen] = React.useState(false);
  const [search, setSearch] = React.useState("");
  const q = useDebounce(search, 200).trim();

  const zones = useQuery({
    queryKey: ["clockTimezones", q],
    queryFn: () => getClockTimezones(1, q),
    enabled: open,
    staleTime: Infinity,
  });

  const mut = useMutation({
    mutationFn: setSystemTimezone,
    onSuccess: (res) => {
      qc.setQueryData(["systemTimezone"], res);
      qc.invalidateQueries({ queryKey: ["clockSettings"] });
      setOpen(false);
      setSearch("");
    },
  });
  const errorMsg = mut.error?.response?.data?.error || (mut.isError ? "Could not set it." : "");

  return (
    <div className="m-card">
      <div className="m-card-title">Time Zone</div>
      <div
        style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}
      >
        <div>
          <div style={{ fontSize: "1.05rem", fontWeight: 700, color: "#d4dfe8" }}>
            {data?.timezone ?? "…"}
          </div>
          <div style={{ color: "#888", fontSize: "0.75rem", marginTop: 2 }}>
            {data?.local_time ? `Device time ${data.local_time}. ` : ""}
            Used by the clock, baby log, sports and schedules.
          </div>
        </div>
        <button
          className="m-btn m-btn-neutral"
          style={{ fontSize: "0.8rem", padding: "6px 14px", height: "auto", flex: "none" }}
          onClick={() => setOpen((o) => !o)}
          disabled={mut.isPending}
        >
          {mut.isPending ? "Saving…" : open ? "Close" : "Change"}
        </button>
      </div>

      {open && (
        <div style={{ marginTop: 12 }}>
          <input
            className="m-input"
            type="text"
            placeholder="Search, e.g. New_York"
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
            {(zones.data?.timezones ?? []).map((tz) => {
              const current = tz === data?.timezone;
              return (
                <div
                  key={tz}
                  onClick={() => !current && !mut.isPending && mut.mutate(tz)}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    padding: "9px 12px",
                    cursor: current ? "default" : "pointer",
                    borderBottom: "1px solid #1a2a40",
                    background: current ? "#0a2a18" : "transparent",
                    color: current ? "#29d66e" : "#c8d8e8",
                    fontSize: "0.88rem",
                  }}
                >
                  <span>{tz}</span>
                  {current && <span style={{ fontSize: "0.75rem", fontWeight: 700 }}>ACTIVE</span>}
                </div>
              );
            })}
            {zones.data && zones.data.timezones.length === 0 && (
              <div style={{ padding: "10px 12px", color: "#5a7a9a", fontSize: "0.85rem" }}>
                No time zones match
              </div>
            )}
          </div>
        </div>
      )}
      {errorMsg && (
        <div style={{ color: "#d9534f", fontSize: "0.75rem", marginTop: "0.5rem" }}>{errorMsg}</div>
      )}
    </div>
  );
}
