import { apiClient } from "@/lib/api/client";
import type {
  BulkReviewResponse,
  EvidencePatchRequest,
  PatchResultResponse,
  ReviewStatusValue,
} from "../types/evidenceSearch";
import type { ReviewAuditEventResponse } from "@/lib/types/evidence";

export async function patchEvidence(
  canonicalEvidenceId: string,
  body: EvidencePatchRequest,
): Promise<PatchResultResponse> {
  const { data } = await apiClient.patch<PatchResultResponse>(
    `/evidence/${canonicalEvidenceId}`,
    body,
  );
  return data;
}

export async function listAuditEvents(
  canonicalEvidenceId?: string,
  limit = 50,
  sourceDocumentId?: string,
): Promise<ReviewAuditEventResponse[]> {
  const params: Record<string, string | number> = { limit };
  if (canonicalEvidenceId) {
    params.canonical_evidence_id = canonicalEvidenceId;
  }
  if (sourceDocumentId) {
    params.source_document_id = sourceDocumentId;
  }
  const { data } = await apiClient.get<ReviewAuditEventResponse[]>(
    "/delta-audit/",
    { params },
  );
  return data;
}

/** Approve/reject every mention of one aggregated evidence field. */
export async function bulkReviewEvidence(
  canonicalEvidenceIds: string[],
  newStatus: ReviewStatusValue,
  changeReason?: string,
): Promise<BulkReviewResponse> {
  const { data } = await apiClient.post<BulkReviewResponse>(
    "/evidence/bulk-review",
    {
      canonical_evidence_ids: canonicalEvidenceIds,
      new_status: newStatus,
      change_reason: changeReason,
    },
  );
  return data;
}
