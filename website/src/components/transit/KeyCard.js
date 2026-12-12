import * as React from "react";
import { useNotify } from "../../hooks/useNotify";
import { errorText } from "../../hooks/useTransit";

// Save, test or remove an API key. The saved key never comes back from the
// API; only `hasKey` and the last 4 characters (`hint`) do.
export default function KeyCard({ title, label, hasKey, hint, help, onSave, onTest }) {
  const { start, ok, fail } = useNotify();
  const [value, setValue] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  const run = async (msg, fn, done) => {
    setBusy(true);
    const id = start(msg);
    try {
      await fn();
      ok(id, done);
      return true;
    } catch (err) {
      fail(id, new Error(errorText(err)));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    const key = value.trim();
    if (!key) return;
    const saved = await run("Saving…", () => onSave(key), "Saved.");
    if (saved) {
      setValue("");
      await run("Testing…", onTest, "Key works.");
    }
  };

  return (
    <div className="m-card">
      <div className="m-card-title">
        {title}
        <span
          className={`m-badge ${hasKey ? "m-badge-green" : "m-badge-gray"}`}
          style={{ marginLeft: 8 }}
        >
          {hasKey ? (hint ? `Saved ••••${hint}` : "Saved") : "Not set"}
        </span>
      </div>
      {help && (
        <div className="m-form-desc" style={{ marginBottom: 10 }}>
          {help}
        </div>
      )}
      <label className="m-form-label" htmlFor={`key-${title}`}>
        {hasKey ? `Replace ${label}` : label}
      </label>
      <div style={{ display: "flex", gap: 8 }}>
        <input
          id={`key-${title}`}
          className="m-input"
          type="password"
          autoComplete="off"
          spellCheck={false}
          placeholder="Paste here"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && save()}
          style={{ flex: 1 }}
        />
        <button className="m-btn m-btn-primary" disabled={busy || !value.trim()} onClick={save}>
          Save
        </button>
      </div>
      {hasKey && (
        <div className="m-btn-row" style={{ marginTop: 10 }}>
          <button
            className="m-btn m-btn-neutral"
            disabled={busy}
            onClick={() => run("Testing…", onTest, "Key works.")}
          >
            Test
          </button>
          <button
            className="m-btn m-btn-danger"
            disabled={busy}
            onClick={() => run("Removing…", () => onSave(""), "Removed.")}
          >
            Remove
          </button>
        </div>
      )}
    </div>
  );
}
