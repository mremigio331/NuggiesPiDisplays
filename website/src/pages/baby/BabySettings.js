import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import SettingsHeader from "../../components/shared/SettingsHeader";
import LoadingSpinner from "../../components/shared/LoadingSpinner";
import { useBabySettings } from "../../hooks/useBabyLog";
import { updateBabySettings } from "../../services/API";
import { useNotify } from "../../hooks/useNotify";

export default function BabySettings() {
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const { data, isLoading, isError } = useBabySettings();
  const saved = data?.default_ounces ?? "";
  const [ounces, setOunces] = React.useState("");
  React.useEffect(() => setOunces(saved), [saved]);

  const save = async (value) => {
    const id = start();
    try {
      qc.setQueryData(["babySettings"], await updateBabySettings({ default_ounces: value }));
      ok(id);
    } catch (err) {
      fail(id, new Error(err?.response?.data?.detail ?? err.message));
    }
  };

  return (
    <div>
      <SettingsHeader title="Baby Settings" backTo="/baby" />
      {isLoading ? (
        <LoadingSpinner />
      ) : isError ? (
        <div className="m-card" style={{ color: "#e05050" }}>
          Could not load Baby settings.
        </div>
      ) : (
        <div className="m-card">
          <div className="m-card-title">Default feed amount</div>
          <div className="m-form-desc" style={{ marginBottom: 10 }}>
            Fills in the ounces when you log a feed. Siri and shortcuts use it too. Leave it empty
            to log feeds with no amount.
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              className="m-input"
              type="number"
              inputMode="decimal"
              min="0.5"
              max="20"
              step="0.5"
              placeholder="No default"
              value={ounces}
              onChange={(e) => setOunces(e.target.value)}
              style={{ width: 120 }}
            />
            <span style={{ color: "#8aa0b8" }}>oz</span>
            {String(ounces) !== String(saved) && (
              <button
                className="m-btn m-btn-primary"
                onClick={() => save(ounces === "" ? null : Number(ounces))}
              >
                Save
              </button>
            )}
            {saved !== "" && String(ounces) === String(saved) && (
              <button className="m-btn m-btn-neutral" onClick={() => save(null)}>
                Clear
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
