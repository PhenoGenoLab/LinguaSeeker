import type { ChatPipelineStatus } from "./chatConfig";

const STORAGE_KEY = "chat.pipelineStatus.v1";

export function readPersistedPipelineStatuses(): Record<string, ChatPipelineStatus> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const result: Record<string, ChatPipelineStatus> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (!value || typeof value !== "object" || Array.isArray(value)) continue;
      const candidate = value as Partial<ChatPipelineStatus>;
      if (typeof candidate.runId !== "string" || typeof candidate.status !== "string") continue;
      result[key] = {
        runId: candidate.runId,
        status: candidate.status,
        phases: candidate.phases,
        ...(typeof candidate.errorPhase === "number" ? { errorPhase: candidate.errorPhase } : {}),
        ...(candidate.trackingInterrupted === true ? { trackingInterrupted: true } : {}),
      };
    }
    return result;
  } catch {
    return {};
  }
}

export function writePersistedPipelineStatuses(
  statuses: Record<string, ChatPipelineStatus>,
): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(statuses));
  } catch {
    // Persistence is an enhancement; the in-memory card still works.
  }
}
