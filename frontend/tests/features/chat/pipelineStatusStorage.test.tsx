import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { useSessionUIState } from "../../../src/features/chat/components/useSessionUIState";
import {
  readPersistedPipelineStatuses,
  writePersistedPipelineStatuses,
} from "../../../src/features/chat/components/pipelineStatusStorage";

beforeEach(() => {
  window.localStorage.clear();
});

describe("pipeline status persistence", () => {
  it("ignores malformed persisted entries", () => {
    window.localStorage.setItem(
      "chat.pipelineStatus.v1",
      JSON.stringify({
        good: { runId: "run-1", status: "running" },
        bad: { status: "running" },
      }),
    );

    expect(readPersistedPipelineStatuses()).toEqual({
      good: { runId: "run-1", status: "running" },
    });
  });

  it("restores and updates the active chat session pipeline card", () => {
    writePersistedPipelineStatuses({
      session1: { runId: "run-1", status: "running" },
    });

    const { result } = renderHook(() => useSessionUIState("session1"));

    expect(result.current.pipelineStatus).toEqual({
      runId: "run-1",
      status: "running",
    });

    act(() => {
      result.current.setPipelineStatus({
        runId: "run-2",
        status: "completed",
      });
    });

    expect(result.current.pipelineStatus?.runId).toBe("run-2");
    expect(readPersistedPipelineStatuses().session1).toEqual({
      runId: "run-2",
      status: "completed",
    });
  });

  it("retains the interruption marker rather than presenting an interrupted run as live after reload", () => {
    const status = { runId: "run-1", status: "running", trackingInterrupted: true };
    writePersistedPipelineStatuses({ session1: status });
    const { result } = renderHook(() => useSessionUIState("session1"));
    expect(result.current.pipelineStatus).toEqual(status);
  });
});
