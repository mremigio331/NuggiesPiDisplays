import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import CycleViewsEditor, { cycleHelpers, labelFor } from "../cycle/CycleViewsEditor";
import { useNotify } from "../../hooks/useNotify";
import {
  createCycle,
  deleteCycle,
  getCycles,
  startCycle,
  stopCycle,
  updateCycle,
} from "../../services/API";

export default function CycleSection() {
  const qc = useQueryClient();
  const { error: notifyError } = useNotify();
  const { data } = useQuery({ queryKey: ["cycles"], queryFn: getCycles });
  const [draft, setDraft] = React.useState(null);
  // Set when Save is pressed with a blank name; outlines the name box in red.
  const [nameMissing, setNameMissing] = React.useState(false);

  const onSaved = (saved) => {
    qc.setQueryData(["cycles"], saved);
    // The schedule's cycle picker and the nav bar label both depend on this.
    qc.invalidateQueries({ queryKey: ["schedule"] });
    qc.invalidateQueries({ queryKey: ["systemStatus"] });
  };
  const options = { onSuccess: onSaved, onError: notifyError };
  const startMut = useMutation({ mutationFn: startCycle, ...options });
  const stopMut = useMutation({ mutationFn: stopCycle, ...options });
  const deleteMut = useMutation({ mutationFn: deleteCycle, ...options });
  const saveMut = useMutation({
    mutationFn: ({ id, ...body }) => (id ? updateCycle(id, body) : createCycle(body)),
    onSuccess: (saved) => {
      onSaved(saved);
      setDraft(null);
    },
    onError: notifyError,
  });

  if (!data) return null;

  const { optionLabels, countTurns } = cycleHelpers(data);

  const summarize = (cycle) =>
    cycle.views
      .map((v) => labelFor(v.mode) + (v.options?.length ? ` · ${optionLabels(v)}` : ""))
      .join(" → ");

  const draftTurns = draft ? countTurns(draft.views) : 0;

  return (
    <div className="m-card">
      <div className="m-card-title">Saved cycles</div>
      <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: "0.6rem" }}>
        Named lists of views you can start any time or from a schedule rule.
      </div>

      {data.saved.length === 0 && !draft && (
        <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: "0.6rem" }}>
          No cycles saved yet.
        </div>
      )}

      {!draft &&
        data.saved.map((cycle) => {
          const active = data.active_id === cycle.id;
          return (
            <div key={cycle.id} style={{ marginBottom: 12 }}>
              <div className="m-status-row" style={{ marginBottom: 4 }}>
                <span className={`m-badge ${active ? "m-badge-blue" : "m-badge-gray"}`}>
                  {cycle.name}
                </span>
                <span style={{ color: "#888", fontSize: "0.72rem" }}>{cycle.minutes} min each</span>
              </div>
              <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: 6 }}>
                {summarize(cycle)}
              </div>
              <div className="m-btn-row">
                <button
                  className={`m-btn ${active ? "m-btn-active" : "m-btn-neutral"}`}
                  onClick={() => (active ? stopMut.mutate() : startMut.mutate(cycle.id))}
                >
                  {active ? "Stop" : "Start"}
                </button>
                <button
                  className="m-btn m-btn-neutral"
                  onClick={() => setDraft({ ...cycle, views: cycle.views.map((v) => ({ ...v })) })}
                >
                  Edit
                </button>
                <button className="m-btn m-btn-danger" onClick={() => deleteMut.mutate(cycle.id)}>
                  Delete
                </button>
              </div>
            </div>
          );
        })}

      {draft && (
        <div>
          <input
            className="m-input"
            placeholder="Cycle name"
            maxLength={data.max_name_length}
            value={draft.name}
            aria-invalid={nameMissing}
            style={{
              width: "100%",
              marginBottom: 8,
              ...(nameMissing ? { border: "1px solid #e05050" } : {}),
            }}
            onChange={(e) => {
              setNameMissing(false);
              setDraft({ ...draft, name: e.target.value });
            }}
          />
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
              value={draft.minutes}
              onChange={(e) => setDraft({ ...draft, minutes: Number(e.target.value) })}
            />
          </div>

          <CycleViewsEditor
            data={data}
            views={draft.views}
            minutes={draft.minutes}
            onChange={(views) => setDraft({ ...draft, views })}
          />

          <div
            className="m-notif m-notif-info"
            style={{ fontSize: "0.72rem", padding: "6px 10px", marginTop: 8 }}
          >
            {draftTurns < 2
              ? "Pick at least 2 views."
              : `${draftTurns} turns × ${draft.minutes} min = ${draftTurns * draft.minutes} min per loop.`}
          </div>
        </div>
      )}

      <div className="m-btn-row" style={{ marginTop: "0.6rem" }}>
        {draft ? (
          <>
            <button
              className="m-btn m-btn-primary"
              disabled={saveMut.isPending || draftTurns < 2}
              onClick={() => {
                if (!draft.name.trim()) {
                  setNameMissing(true);
                  return;
                }
                saveMut.mutate(draft);
              }}
            >
              Save
            </button>
            <button
              className="m-btn m-btn-neutral"
              onClick={() => {
                setNameMissing(false);
                setDraft(null);
              }}
            >
              Cancel
            </button>
          </>
        ) : (
          <button
            className="m-btn m-btn-neutral"
            onClick={() => setDraft({ name: "", minutes: data.minutes.min, views: [] })}
          >
            New Cycle
          </button>
        )}
      </div>
    </div>
  );
}
