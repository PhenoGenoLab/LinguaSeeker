import { ApiError } from "@/lib/api/error";
import { apiClient } from "@/lib/api/client";
import type {
  PipelineRunListResponse,
  PipelineRunRequest,
  PipelineRunResponse,
  PipelineStatusResponse,
  RunObservability,
  StandardizedEntityListResponse,
} from "../types/pipeline";

/** Start a new pipeline run (POST /pipeline/run). */
export async function startPipelineRun(
  body: PipelineRunRequest,
): Promise<PipelineRunResponse> {
  const { data } = await apiClient.post<PipelineRunResponse>(
    "/pipeline/run",
    body,
  );
  return data;
}

/** Get pipeline run status (GET /pipeline/runs/{id}/status). */
export async function getPipelineStatus(
  runId: string,
): Promise<PipelineStatusResponse> {
  const { data } = await apiClient.get<PipelineStatusResponse>(
    `/pipeline/runs/${runId}/status`,
  );
  return data;
}

/** Get run manifest: phases, models, artifacts, and failure facts. */
export async function getRunObservability(
  runId: string,
): Promise<RunObservability> {
  const { data } = await apiClient.get<RunObservability>(
    `/pipeline/runs/${runId}/observability`,
  );
  return data;
}

/** Get distinct standardized entities for one run (GET /pipeline/runs/{id}/standardized-entities). */
export async function getStandardizedEntities(
  runId: string,
): Promise<StandardizedEntityListResponse> {
  const { data } = await apiClient.get<StandardizedEntityListResponse>(
    `/pipeline/runs/${runId}/standardized-entities`,
  );
  return data;
}

export interface ListPipelineRunsParams {
  limit?: number;
  offset?: number;
  status?: string;
  search?: string;
  group_duplicates?: boolean;
  include_archived?: boolean;
}

/** Archive or restore a terminal pipeline run. */
export async function archivePipelineRun(
  runId: string,
  archived = true,
): Promise<{ processing_run_id: string; archived: boolean; archived_at: string | null }> {
  const { data } = await apiClient.post(
    `/pipeline/runs/${runId}/archive`,
    undefined,
    { params: { archived } },
  );
  return data;
}

/**
 * List pipeline runs (GET /pipeline/runs) with server-side pagination and filtering.
 * Tolerates 404 / 501 from backends that have not yet shipped the list
 * endpoint — returns an empty list so the UI can render an empty state
 * rather than an error.
 */
export async function listPipelineRuns(
  params: ListPipelineRunsParams = {},
): Promise<PipelineRunListResponse> {
  try {
    const { data } = await apiClient.get<PipelineRunListResponse>(
      "/pipeline/runs",
      { params },
    );
    return data;
  } catch (err) {
    if (err instanceof ApiError) {
      if (err.status === 404 || err.status === 501) {
        return { items: [], total: 0 };
      }
    }
    throw err;
  }
}

/** Cancel an active pipeline run. */
export async function cancelPipelineRun(
  runId: string,
): Promise<{ processing_run_id: string; status: string; message?: string | null }> {
  const { data } = await apiClient.post(
    `/pipeline/runs/${runId}/cancel`,
  );
  return data;
}
