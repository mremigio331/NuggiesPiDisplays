import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addBabyLog,
  deleteBabyLog,
  editBabyLog,
  getBabyLog,
  getBabySettings,
} from "../services/API";

// Polls so a feed logged from Siri or another phone shows up without a reload.
export function useBabyLog() {
  const { data, dataUpdatedAt, isLoading, isError } = useQuery({
    queryKey: ["babyLog"],
    queryFn: () => getBabyLog(200),
    refetchInterval: 15000,
  });
  return { data, dataUpdatedAt, isLoading, isError };
}

export function useBabyLogActions() {
  const qc = useQueryClient();
  const done = () => {
    qc.invalidateQueries({ queryKey: ["babyLog"] });
    qc.invalidateQueries({ queryKey: ["babyAlert"] });
  };
  // body: { type, at?, ounces? }
  const add = useMutation({ mutationFn: (body) => addBabyLog(body), onSuccess: done });
  const remove = useMutation({ mutationFn: (id) => deleteBabyLog(id), onSuccess: done });
  // { id, at?, ounces? }
  const edit = useMutation({
    mutationFn: ({ id, ...body }) => editBabyLog(id, body),
    onSuccess: done,
  });
  return { add, remove, edit };
}

// The device's "now" in ms, ticking every 10 seconds. It counts from the Pi's
// clock (the `now` in the last response), so a phone with a wrong clock still
// shows the right "ago".
export function useDeviceNowMs(data, dataUpdatedAt) {
  const [tick, setTick] = React.useState(() => Date.now());
  React.useEffect(() => {
    const id = setInterval(() => setTick(Date.now()), 10000);
    return () => clearInterval(id);
  }, []);
  if (!data?.now || !dataUpdatedAt) return tick;
  return Date.parse(data.now) + (tick - dataUpdatedAt);
}

export function useBabySettings() {
  return useQuery({ queryKey: ["babySettings"], queryFn: getBabySettings, staleTime: 60000 });
}
