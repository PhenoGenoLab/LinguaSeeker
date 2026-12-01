import { useQuery } from "@tanstack/react-query";
import { listPipelineAuditEvents } from "../services/audit";
import type { PipelineAuditEventQuery } from "../types/audit";

/** Fetch the derived pipeline/translation audit timeline. */
export function usePipelineAuditEvents(query: PipelineAuditEventQuery = {}) {
  return useQuery({
    queryKey: [
      "audit",
      "pipeline-events",
      query.processing_run_id,
      query.source_document_id,
      query.limit,
    ],
    queryFn: () => listPipelineAuditEvents(query),
    refetchInterval: 10_000,
    staleTime: 5_000,
  });
}
