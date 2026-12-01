/** Query parameters for listing audit events. */
export interface AuditEventQuery {
  canonical_evidence_id?: string;
  source_document_id?: string;
  reviewer_id?: string;
  limit?: number;
}

/** One derived pipeline/translation audit event. */
export interface PipelineAuditEvent {
  event_id: string;
  kind: "run" | "phase" | "translation";
  processing_run_id: string;
  source_document_id: string;
  title?: string | null;
  phase: string;
  status: string;
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds?: number | null;
  provider?: string | null;
  model?: string | null;
  prompt_version?: string | null;
  source_hash?: string | null;
  artifact_paths: string[];
  error_message?: string | null;
  metadata: Record<string, unknown>;
}

export interface PipelineAuditEventList {
  items: PipelineAuditEvent[];
  total: number;
}

export interface PipelineAuditEventQuery {
  processing_run_id?: string;
  source_document_id?: string;
  limit?: number;
}

export type { DeltaEntry, ReviewStatusValue, ReviewAuditEventResponse } from "@/lib/types/evidence";
