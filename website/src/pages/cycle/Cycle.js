import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import CycleSection from "../../components/system/CycleSection";
import CycleViewsEditor, { cycleHelpers } from "../../components/cycle/CycleViewsEditor";
import { useNotify } from "../../hooks/useNotify";
import { createCycle, getCycles, startCycle, startQuickCycle, stopCycle } from "../../services/API";

// The Cycle tab: add features in the order to show them, pick each one's
// options, and start right away or save as a named cycle. Saved cycles are
// managed below.
export default function Cycle() {
  const qc = useQueryClient();
  const { error: notifyError } = useNotify();
  const { data } = useQuery({ queryKey: ["cycles"], queryFn: getCycles });

  // The ordered views to rotate through: [{ mode, options? }].
  const [views, setViews] = React.useState(null);
  const [minutes, setMinutes] = React.useState(null);
  const [name, setName] = React.useState("");
  const [nameMissing, setNameMissing] = React.useState(false);

  // Start from the last quick cycle so a restart is one tap.
  React.useEffect(() => {
    if (!data || views !== null) return;
    setViews((data.quick?.views ?? []).map((v) => ({ ...v })));
    setMinutes(data.quick?.minutes ?? data.minutes.min);
  }, [data, views]);

  const onSaved = (saved) => {
    qc.setQueryData(["cycles"], saved);
    qc.invalidateQueries({ queryKey: ["schedule"] });
    qc.invalidateQueries({ queryKey: ["systemStatus"] });
  };
  const quickMut = useMutation({
    mutationFn: startQuickCycle,
    onSuccess: onSaved,
    onError: notifyError,
  });
  const stopMut = useMutation({ mutationFn: stopCycle, onSuccess: onSaved, onError: notifyError });
  const saveMut = useMutation({
    mutationFn: async ({ start, ...body }) => {
      const saved = await createCycle(body);
      if (!start) return saved;
      // The new cycle is the last one saved with this name.
      const made = [...saved.saved].reverse().find((c) => c.name === body.name.trim());
      return made ? startCycle(made.id) : saved;
    },
    onSuccess: (saved) => {
      onSaved(saved);
      setName("");
    },
    onError: notifyError,
  });

  if (!data || views === null) return null;

  const stepCount = cycleHelpers(data).countTurns(views);
  const minutesOk = minutes >= data.minutes.min && minutes <= data.minutes.max;
  const ready = stepCount >= 2 && minutesOk;

  const active = data.active_id;
  const activeName =
    active === "quick" ? data.quick?.name : data.saved.find((c) => c.id === active)?.name;

  return (
    <div>
      <div className="m-section-title">Cycle</div>
      <div className="m-section-sub">Rotate the display through several views</div>

      {active && (
        <div className="m-card">
          <div className="m-status-row">
            <span className="m-badge m-badge-blue">🔁 {activeName}</span>
            <button
              className="m-btn m-btn-danger"
              style={{ flex: "0 0 auto" }}
              disabled={stopMut.isPending}
              onClick={() => stopMut.mutate()}
            >
              Stop cycle
            </button>
          </div>
        </div>
      )}

      <div className="m-card">
        <div className="m-card-title">Quick cycle</div>
        <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: "0.6rem" }}>
          Add features in the order to show them. Picking a mode or pressing a board button stops
          the cycle.
        </div>

        <div className="m-toggle-row">
          <span className="m-label">
            Minutes on each view ({data.minutes.min}–{data.minutes.max})
          </span>
          <input
            type="number"
            className="m-input"
            style={{ width: "5rem" }}
            min={data.minutes.min}
            max={data.minutes.max}
            value={minutes}
            onChange={(e) => setMinutes(Number(e.target.value))}
          />
        </div>

        <CycleViewsEditor data={data} views={views} minutes={minutes} onChange={setViews} />

        <div
          className="m-notif m-notif-info"
          style={{ fontSize: "0.72rem", padding: "6px 10px", marginTop: 8 }}
        >
          {stepCount < 2
            ? "Pick at least 2 views."
            : `${stepCount} turns × ${minutes} min = ${stepCount * minutes} min per loop.`}
        </div>

        <div className="m-btn-row" style={{ marginTop: "0.6rem" }}>
          <button
            className="m-btn m-btn-primary"
            disabled={!ready || quickMut.isPending}
            onClick={() => quickMut.mutate({ minutes, views })}
          >
            {active === "quick" ? "Restart cycle" : "Start cycle"}
          </button>
        </div>

        <div style={{ marginTop: "0.8rem" }}>
          <input
            className="m-input"
            placeholder="Name to save these picks"
            maxLength={data.max_name_length}
            value={name}
            aria-invalid={nameMissing}
            style={{
              width: "100%",
              marginBottom: 8,
              ...(nameMissing ? { border: "1px solid #e05050" } : {}),
            }}
            onChange={(e) => {
              setNameMissing(false);
              setName(e.target.value);
            }}
          />
          <div className="m-btn-row">
            {[false, true].map((start) => (
              <button
                key={String(start)}
                className="m-btn m-btn-neutral"
                disabled={!ready || saveMut.isPending}
                onClick={() => {
                  if (!name.trim()) {
                    setNameMissing(true);
                    return;
                  }
                  saveMut.mutate({ name, minutes, views, start });
                }}
              >
                {start ? "Save & start" : "Save"}
              </button>
            ))}
          </div>
        </div>
      </div>

      <CycleSection />
    </div>
  );
}
