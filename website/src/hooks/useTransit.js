import { useQuery } from "@tanstack/react-query";
import {
  getTransitSettings,
  getFerryVessels,
  getFerryTerminals,
  getFerrySailings,
  getSoundTransitNext,
  getRailroadNext,
} from "../services/API";

export const TRANSIT_KEY = ["transitSettings"];

export function useTransitSettings() {
  return useQuery({ queryKey: TRANSIT_KEY, queryFn: getTransitSettings, staleTime: 10000 });
}

// Upstream data is only asked for once a key is saved (`enabled`), so nothing
// calls WSF or Sound Transit until the user pastes a key in Settings.
export function useFerryVessels(enabled) {
  return useQuery({
    queryKey: ["ferryVessels"],
    queryFn: getFerryVessels,
    enabled,
    refetchInterval: 15000,
    staleTime: 10000,
    retry: false,
  });
}

export function useFerryTerminals(enabled) {
  return useQuery({
    queryKey: ["ferryTerminals"],
    queryFn: getFerryTerminals,
    enabled,
    staleTime: 3600000,
    retry: false,
  });
}

export function useFerrySailings(terminalId, enabled) {
  return useQuery({
    queryKey: ["ferrySailings", terminalId],
    queryFn: () => getFerrySailings(terminalId),
    enabled: enabled && terminalId != null,
    refetchInterval: 30000,
    staleTime: 25000,
    retry: false,
  });
}

export function useSoundTransitNext(enabled) {
  return useQuery({
    queryKey: ["soundTransitNext"],
    queryFn: getSoundTransitNext,
    enabled,
    refetchInterval: 30000,
    staleTime: 25000,
  });
}

export function useRailroadNext(rr) {
  return useQuery({
    queryKey: ["railroadNext", rr],
    queryFn: () => getRailroadNext(rr),
    refetchInterval: 30000,
    staleTime: 25000,
  });
}

// API errors carry a short status in `detail`; turn it into words.
const STATUS_TEXT = {
  no_key: "No key saved yet.",
  bad_key: "The key was refused. Check it in Settings.",
  unreachable: "Could not reach the service. Retrying…",
};

export function errorText(err) {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return STATUS_TEXT[detail] ?? detail;
  return err?.message ?? "Something went wrong.";
}
