import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { updateTransitAgency } from "../../services/API";
import { TRANSIT_KEY } from "../../hooks/useTransit";
import { useNotify } from "../../hooks/useNotify";

export const AGENCIES = [
  { key: "mta", label: "NYC Subway" },
  { key: "metronorth", label: "Metro-North" },
  { key: "lirr", label: "LIRR" },
  { key: "soundtransit", label: "Sound Transit" },
  { key: "ferry", label: "WA Ferries" },
];

// Picking an agency also picks what the LED panel shows in Transit mode.
export default function AgencyPicker({ agency }) {
  const qc = useQueryClient();
  const { start, ok, fail } = useNotify();
  const mut = useMutation({
    mutationFn: updateTransitAgency,
    onMutate: () => start("Switching…"),
    onSuccess: (data, _v, id) => {
      qc.setQueryData(TRANSIT_KEY, data);
      ok(id, "Display updated.");
    },
    onError: (err, _v, id) => fail(id, err),
  });

  return (
    <div className="m-tabs" role="tablist" style={{ marginBottom: 12 }}>
      {AGENCIES.map(({ key, label }) => (
        <button
          key={key}
          role="tab"
          aria-selected={agency === key}
          className={`m-tab ${agency === key ? "m-tab-active" : ""}`}
          disabled={mut.isPending}
          onClick={() => agency !== key && mut.mutate(key)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
