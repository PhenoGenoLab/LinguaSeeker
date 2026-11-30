import { useQuery } from "@tanstack/react-query";
import { getRunObservability } from "../services/pipeline";
import type { RunObservability } from "../types/pipeline";

const TERMINAL_STATUSES = new Set(["completed", "failed", "skipped"]);

export function useRunObservability(runId: string) {
  return useQuery<RunObservability>({
    queryKey: ["pipeline", "observability", runId],
    queryFn: () => getRunObservability(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.pipeline_status;
      return TERMINAL_STATUSES.has(status ?? "") ? false : 5000;
    },
    staleTime: 3000,
  });
}
