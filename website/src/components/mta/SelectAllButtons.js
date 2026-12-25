import * as React from "react";

// Select all / Deselect all for a station rotation list. With a filter typed,
// they act on the stations shown only, and say how many.
export default function SelectAllButtons({ shown, filtering, busy, onSet }) {
  const suffix = filtering ? ` (${shown})` : "";
  return (
    <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
      <button
        className="m-btn m-btn-neutral"
        style={{ flex: 1 }}
        disabled={busy || shown === 0}
        onClick={() => onSet(true)}
      >
        Select all{suffix}
      </button>
      <button
        className="m-btn m-btn-neutral"
        style={{ flex: 1 }}
        disabled={busy || shown === 0}
        onClick={() => onSet(false)}
      >
        Deselect all{suffix}
      </button>
    </div>
  );
}
