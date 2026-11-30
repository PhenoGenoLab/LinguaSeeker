import type { ProcessingStatus, PhaseId } from "@/lib/types/common";

export type { ProcessingStatus, PhaseId };

/** POST /pipeline/run request body. */
export interface PipelineRunRequest {
  source_type: "local" | "online";
  mode: "full" | "phase";
  /** Base64-encoded file content for local uploads. */
  content_base64?: string;
  filename?: string;
  /** Pre-parsed markdown (bypasses Phase 1 parsing). */
  pre_parsed_markdown?: string;
  /** Online query string for literature search. */
  query?: string;
  identifiers?: string[];
  /** Target phase number (1-4) when mode is "phase". */
  target_phase?: number;
  /** Existing run ID for phase 2/3/4 reruns. */
  processing_run_id?: string;
  /** Target gene-disease hypothesis for extraction. */
  target?: {
    gene_symbol?: string;
    disease_name?: string;
    variant_hgvs_p?: string;
    clingen_entry_id?: string;
  };
}

/** POST /pipeline/run response body. */
export interface PipelineRunResponse {
  processing_run_id: string;
  source_document_id: string;
  status: string;
  status_url: string;
}

/** Per-phase sub-node entry reported by backend (e.g. one literature provider, one LLM step). */
export interface PhaseNode {
  /** Stable identifier for the sub-node within a phase. */
  node_id: string;
  /** Human label, e.g. "Crossref fetch", "PubMed translation". */
  label: string;
  status: ProcessingStatus;
  /** Optional sub-step progress 0..1. */
  progress?: number | null;
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds?: number | null;
  /** Counter metric — documents fetched, items extracted, etc. */
  count?: number | null;
  /** Free-form metric values (e.g. {"tokens": 1234, "items": 8}). */
  metrics?: Record<string, number | string> | null;
  error?: Record<string, unknown> | string | null;
}

/** Per-phase status detail (matches backend PhaseStatusResponse). */
export interface PhaseStatus {
  status: ProcessingStatus;
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds?: number | null;
  error?: Record<string, unknown> | null;
  summary?: Record<string, unknown> | null;
  /** Backend may surface fine-grained sub-nodes; UI degrades gracefully when absent. */
  nodes?: PhaseNode[];
  /** Aggregated count surfaced by the backend for the phase, e.g. documents_collected. */
  count?: number | null;
}

/** GET /pipeline/runs/{id}/status response body. */
export interface PipelineStatusResponse {
  processing_run_id: string;
  source_document_id: string;
  pipeline_status: ProcessingStatus;
  current_phase?: string | null;
  skip_standardization_reason?: string | null;
  /** Dict keyed by phase_id ("acquisition", "parsing", "fact_chain", "standardization"). */
  phases: Record<string, PhaseStatus>;
  error_message?: string | null;
  error_phase?: number | null;
  started_at?: string | null;
  completed_at?: string | null;
  /** Total elapsed seconds, backend-computed when available. */
  elapsed_seconds?: number | null;
  /** Optional human title — e.g. original query or filename. */
  title?: string | null;
}

/** A persisted artifact path attached to one pipeline run. */
export interface RunArtifact {
  key: string;
  path: string;
  exists: boolean;
  size_bytes: number | null;
}

/** Model/prompt identity used by one pipeline stage. */
export interface RunModelUsage {
  stage: string;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
}

/** GET /pipeline/runs/{id}/observability response. */
export interface RunObservability {
  processing_run_id: string;
  source_document_id: string;
  pipeline_status: ProcessingStatus;
  title?: string | null;
  source_key?: string | null;
  source_hash?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  elapsed_seconds?: number | null;
  error_message?: string | null;
  error_phase?: number | null;
  phases: Record<string, PhaseStatus>;
  models: RunModelUsage[];
  artifacts: RunArtifact[];
  prompt_versions: Record<string, string>;
}

/** One distinct normalized entity bound to a run's evidence. */
export interface StandardizedEntity {
  entity_id: string;
  entity_type: "gene" | "variant" | "disease" | "phenotype" | string;
  external_id?: string | null;
  display_name: string;
  standardization_status: "standardized" | "ambiguous" | "unmapped" | string;
  raw_texts: string[];
  occurrence_count: number;
}

/** GET /pipeline/runs/{id}/standardized-entities response body. */
export interface StandardizedEntityListResponse {
  items: StandardizedEntity[];
  total: number;
}

/** Compact summary used in the run-history list. */
export interface PipelineRunSummary {
  processing_run_id: string;
  pipeline_status: ProcessingStatus;
  title?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  elapsed_seconds?: number | null;
  current_phase?: string | null;
  /** Number of phases that reached a terminal status — drives the inline progress bar. */
  completed_phases?: number;
  /** Total phases known for this run. */
  total_phases?: number;
  /** Number of runs collapsed into this row when grouping duplicates. */
  duplicate_count?: number;
  /** Phase that failed and can be retried. */
  error_phase?: number | null;
  archived_at?: string | null;
}

/** GET /pipeline/runs response body. */
export interface PipelineRunListResponse {
  items: PipelineRunSummary[];
  total: number;
}

/** Projected step for the PhaseTimeline component. */
export interface PhaseTimelineStep {
  phaseId: string;
  label: string;
  status: ProcessingStatus;
  duration?: number | null;
}
