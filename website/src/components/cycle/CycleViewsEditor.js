import * as React from "react";
import { DISPLAY_MODES } from "../../constants/display";

export const labelFor = (mode) => (DISPLAY_MODES.find((d) => d.key === mode) || {}).label || mode;

// Option helpers shared by the quick cycle and the saved-cycle editor. `data`
// is the GET /system/cycles payload, which owns every vocabulary.
export function cycleHelpers(data) {
  const allOption = data.all_option;
  // Sports, Weather and Stocks pick several options (or All); Flights picks one.
  const isMulti = (mode) => (data.multi_option_modes ?? ["sports"]).includes(mode);
  const optionsFor = (mode) => {
    const opts = data.mode_options[mode] || [];
    if (!opts.length) return [];
    return isMulti(mode) ? [{ key: allOption, label: "All" }, ...opts] : opts;
  };
  // A new view starts on All (or the first choice, which is "All planes" for
  // Flights).
  const newView = (mode) => {
    const opts = optionsFor(mode);
    if (!opts.length) return { mode };
    return { mode, options: [isMulti(mode) ? allOption : opts[0].key] };
  };
  // How many turns a view takes: sports "All" opens into every league.
  const turnsFor = (view) => {
    const picks = view.options || [];
    if (!picks.length) return 1;
    if (picks.includes(allOption)) {
      return (data.all_expands_modes ?? ["sports"]).includes(view.mode)
        ? (data.all_counts?.[view.mode] ?? data.all_count)
        : 1;
    }
    return picks.length;
  };
  const countTurns = (views) => views.reduce((n, v) => n + turnsFor(v), 0);
  const optionLabels = (view) =>
    (view.options || [])
      .map((key) => (optionsFor(view.mode).find((o) => o.key === key) || {}).label || key)
      .join(", ");
  return { allOption, isMulti, optionsFor, newView, turnsFor, countTurns, optionLabels };
}

const chipStyle = { flex: "0 0 auto", height: 32, padding: "0 10px", fontSize: "0.72rem" };
const smallBtn = { flex: "0 0 auto", height: 32, padding: "0 10px" };

// An ordered list of cycle views. Pick a feature from the dropdown to add it;
// if it has options, they show as chips with All picked. ▲ ▼ change the order.
export default function CycleViewsEditor({ data, views, minutes, onChange }) {
  const { allOption, isMulti, optionsFor, newView, turnsFor } = cycleHelpers(data);

  const setView = (i, patch) =>
    onChange(views.map((v, idx) => (idx === i ? { ...v, ...patch } : v)));
  // All and specific picks are exclusive: tapping All clears the rest, tapping
  // an option drops All, and un-picking the last option falls back to All.
  const toggleOption = (i, key) => {
    if (!isMulti(views[i].mode)) {
      setView(i, { options: [key] });
      return;
    }
    const current = views[i].options || [];
    let next;
    if (key === allOption) next = [allOption];
    else if (current.includes(key)) next = current.filter((k) => k !== key);
    else next = [...current.filter((k) => k !== allOption), key];
    setView(i, { options: next.length ? next : [allOption] });
  };
  const move = (i, delta) => {
    const next = [...views];
    [next[i], next[i + delta]] = [next[i + delta], next[i]];
    onChange(next);
  };
  const remove = (i) => onChange(views.filter((_, idx) => idx !== i));

  return (
    <div>
      {views.length === 0 && (
        <div style={{ color: "#888", fontSize: "0.72rem", marginBottom: 8 }}>
          No features yet. Add one below.
        </div>
      )}

      {views.map((view, i) => {
        const opts = optionsFor(view.mode);
        const turns = turnsFor(view);
        return (
          <div
            key={i}
            style={{ borderBottom: "1px solid #1a2a40", padding: "8px 0", marginBottom: 4 }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <span className="m-toggle-label" style={{ flex: 1 }}>
                {i + 1}. {labelFor(view.mode)}
              </span>
              <button
                className="m-btn m-btn-neutral"
                style={smallBtn}
                disabled={i === 0}
                onClick={() => move(i, -1)}
                aria-label={`Move ${labelFor(view.mode)} up`}
              >
                ▲
              </button>
              <button
                className="m-btn m-btn-neutral"
                style={smallBtn}
                disabled={i === views.length - 1}
                onClick={() => move(i, 1)}
                aria-label={`Move ${labelFor(view.mode)} down`}
              >
                ▼
              </button>
              <button
                className="m-btn m-btn-danger"
                style={smallBtn}
                onClick={() => remove(i)}
                aria-label={`Remove ${labelFor(view.mode)}`}
              >
                ✕
              </button>
            </div>

            {opts.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 6 }}>
                {opts.map((o) => {
                  const picked = (view.options || []).includes(o.key);
                  return (
                    <button
                      key={o.key}
                      className={`m-btn ${picked ? "m-btn-active" : "m-btn-neutral"}`}
                      style={chipStyle}
                      aria-pressed={picked}
                      onClick={() => toggleOption(i, o.key)}
                    >
                      {o.label}
                    </button>
                  );
                })}
              </div>
            )}

            {turns > 1 && (
              <div style={{ color: "#888", fontSize: "0.7rem", marginTop: 4 }}>
                {turns} turns × {minutes} min = {turns * minutes} min
              </div>
            )}
          </div>
        );
      })}

      <select
        className="m-select"
        style={{ width: "100%", marginTop: 8 }}
        value=""
        aria-label="Add a feature"
        onChange={(e) => {
          if (e.target.value) onChange([...views, newView(e.target.value)]);
        }}
      >
        <option value="">+ Add a feature…</option>
        {data.modes.map((m) => (
          <option key={m} value={m}>
            {labelFor(m)}
          </option>
        ))}
      </select>
    </div>
  );
}
