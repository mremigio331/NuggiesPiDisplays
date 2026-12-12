import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getDeviceInfo, updateDeviceInfoSettings } from "../services/API";

// Polls so the stats stay live while the page is open.
export function useDeviceInfo() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["deviceInfo"],
    queryFn: getDeviceInfo,
    refetchInterval: 5000,
  });
  return { data, isLoading, isError };
}

export function useSaveDeviceInfoSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: updateDeviceInfoSettings,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["deviceInfo"] }),
  });
}
