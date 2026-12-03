import "@testing-library/jest-dom/vitest";
import { useState } from "react";
import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PipelineStatusCard } from "@/features/chat/components/forms/PipelineStatusCard";
import { PipelineSummaryCard } from "@/features/chat/components/forms/PipelineSummaryCard";
import { usePipelineActions } from "@/features/chat/components/usePipelineActions";
import type { ChatPipelineStatus } from "@/features/chat/components/chatConfig";
import { getPipelineStatus, startPipelineRun } from "@/features/pipeline/services/pipeline";

vi.mock("@/features/pipeline/services/pipeline", () => ({
  getPipelineStatus: vi.fn(),
  startPipelineRun: vi.fn(),
}));
vi.mock("@/lib/i18n", () => ({
  useI18n: () => ({ t: (key: string, values?: Record<string, string>) => [key, ...Object.values(values ?? {})].join(" ") }),
}));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const runId = "9b38ff47-faca-4a49-9077-be21e65854ea";
const documentId = "source-1";
const setActiveForm = vi.fn();
const setActiveFormSlots = vi.fn();

function useTask(initial: ChatPipelineStatus | null = null) {
  const [pipelineStatus, setPipelineStatus] = useState(initial);
  const actions = usePipelineActions({ pipelineStatus, setPipelineStatus, setActiveForm, setActiveFormSlots });
  return { pipelineStatus, setPipelineStatus, ...actions };
}

describe("Supervisor task confirmation", () => {
  it("keeps the changed target after a rejected start, blocks a same-tick repeat, and locks after success", async () => {
    const onConfirm = vi.fn()
      .mockRejectedValueOnce(new Error("internal credential detail"))
      .mockResolvedValueOnce(undefined);
    render(<PipelineSummaryCard
      slots={{ identifiers: "12345", gene_symbol: "BRCA1", workflow: "bilingual-source-review" }}
      onConfirm={onConfirm}
    />);
    expect(screen.getByText("12345")).toBeVisible();
    const gene = screen.getByRole("textbox", { name: "chat.upload.gene" });
    expect(gene).toHaveValue("BRCA1");
    fireEvent.change(gene, { target: { value: "BRCA2" } });
    const confirm = screen.getByRole("button", { name: "chat.summary.confirm" });
    await act(async () => {
      confirm.click();
      confirm.click();
    });
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onConfirm).toHaveBeenLastCalledWith(expect.objectContaining({ gene_symbol: "BRCA2", identifiers: "12345" }));
    expect(screen.getByRole("alert")).toHaveTextContent("chat.summary.startError");
    expect(screen.queryByText(/internal credential detail/)).not.toBeInTheDocument();
    expect(gene).toHaveValue("BRCA2");
    expect(confirm).toBeEnabled();
    await act(async () => fireEvent.click(confirm));
    expect(onConfirm).toHaveBeenCalledTimes(2);
    expect(onConfirm).toHaveBeenLastCalledWith(expect.objectContaining({ gene_symbol: "BRCA2" }));
    expect(confirm).toBeDisabled();
  });

  it("starts once and tracks only the accepted run using its full ID", async () => {
    vi.useFakeTimers();
    vi.mocked(startPipelineRun).mockResolvedValue({ processing_run_id: runId, source_document_id: documentId, status: "accepted", status_url: `/pipeline/runs/${runId}/status` });
    vi.mocked(getPipelineStatus).mockResolvedValue({
      processing_run_id: runId, source_document_id: documentId, pipeline_status: "failed", error_phase: 1,
      phases: { acquisition: { status: "failed", error: { code: "model_configuration", message: "internal credential detail" } } },
    });
    const { result } = renderHook(() => useTask());
    await act(async () => {
      await Promise.all([
        result.current.handlePipelineConfirm({ identifiers: "12345, 67890", gene_symbol: " BRCA2 " }),
        result.current.handlePipelineConfirm({ identifiers: "12345" }),
      ]);
    });
    expect(startPipelineRun).toHaveBeenCalledTimes(1);
    expect(startPipelineRun).toHaveBeenCalledWith(expect.objectContaining({ identifiers: ["12345", "67890"], target: { gene_symbol: "BRCA2" } }));
    expect(result.current.pipelineStatus).toMatchObject({ runId, status: "accepted" });
    await act(async () => vi.advanceTimersByTimeAsync(1000));
    expect(getPipelineStatus).toHaveBeenCalledWith(runId);
    expect(result.current.pipelineStatus).toMatchObject({ runId, status: "failed", errorPhase: 1 });
    expect(result.current.pipelineStatus?.phases?.acquisition.error).toEqual({ code: "model_configuration" });
    await act(async () => vi.advanceTimersByTimeAsync(20_000));
    expect(getPipelineStatus).toHaveBeenCalledTimes(1);
  });

  it("stops after repeated poll failures without changing the run outcome", async () => {
    vi.useFakeTimers();
    vi.mocked(getPipelineStatus).mockRejectedValue(new Error("Unavailable"));
    const { result } = renderHook(() => useTask({ runId, status: "running" }));
    await act(async () => vi.advanceTimersByTimeAsync(25_000));
    expect(getPipelineStatus).toHaveBeenCalledTimes(10);
    expect(result.current.pipelineStatus).toMatchObject({ runId, status: "running", trackingInterrupted: true });
  });
});

describe("Supervisor task card", () => {
  it.each(["queued", "accepted", "pending"])("shows %s as waiting, not running", (status) => {
    render(<MemoryRouter><PipelineStatusCard runId={runId} status={status} /></MemoryRouter>);
    expect(screen.getByText("chat.status.queued")).toBeVisible();
    expect(screen.getByText("chat.status.waitingToStart")).toBeVisible();
    expect(screen.queryByText("chat.status.running")).not.toBeInTheDocument();
  });

  it("shows the failed stage, unexecuted later stages, and actions for the exact run", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    render(<MemoryRouter><PipelineStatusCard runId={runId} status="failed" phases={{
      acquisition: { status: "failed", error: { code: "model_configuration" } },
      parsing: { status: "pending" },
      fact_chain: { status: "skipped" },
    }} /></MemoryRouter>);
    expect(screen.getByText("chat.status.failedPhase chat.phase.acquisition")).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent("chat.status.modelConfiguration");
    expect(screen.getAllByText(/chat.status.notRun/)).toHaveLength(3);
    expect(screen.getByRole("link", { name: "chat.status.viewRun" })).toHaveAttribute("href", `/pipeline/${runId}`);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "chat.status.copyRunId" })));
    expect(writeText).toHaveBeenCalledWith(runId);
    expect(screen.getByText("chat.status.copied")).toBeVisible();
  });

  it("uses the API's one-based failed stage when the phase snapshot is incomplete", () => {
    render(<MemoryRouter><PipelineStatusCard runId={runId} status="failed" errorPhase={2} /></MemoryRouter>);
    expect(screen.getByText("chat.status.failedPhase chat.phase.parsing")).toBeVisible();
    expect(screen.getAllByText(/chat.status.notRun/)).toHaveLength(2);
  });

  it("replaces the live hint with the tracking interruption without asserting failure", () => {
    const phases = { acquisition: { status: "running" } };
    const { rerender } = render(<MemoryRouter><PipelineStatusCard runId={runId} status="running" phases={phases} /></MemoryRouter>);
    expect(screen.getByText("chat.status.nowPhase chat.phase.acquisitionDesc")).toBeVisible();
    rerender(<MemoryRouter><PipelineStatusCard runId={runId} status="running" phases={phases} trackingInterrupted /></MemoryRouter>);
    expect(screen.getByText("chat.status.trackingPaused")).toBeVisible();
    expect(screen.getByText("chat.status.trackingInterrupted")).toBeVisible();
    expect(screen.queryByText("chat.status.nowPhase chat.phase.acquisitionDesc")).not.toBeInTheDocument();
    expect(screen.queryByText("chat.status.failed")).not.toBeInTheDocument();
  });
});
