import { useCallback, useEffect, useRef, useState } from "react";
import { App } from "antd";
import { useI18n } from "@/lib/i18n";
import { getPipelineStatus, startPipelineRun } from "@/features/pipeline/services/pipeline";
import type { PipelineRunRequest } from "@/features/pipeline/types/pipeline";
import type { PipelineSummarySlots } from "./forms";
import { readFileAsBase64 } from "./forms";
import type { PerSessionUIState } from "./chatConfig";
import type { ChatActionIntent } from "../types/actions";

interface UsePipelineActionsParams {
  pipelineStatus: PerSessionUIState["pipelineStatus"];
  setActiveForm: (intent: ChatActionIntent | null) => void;
  setActiveFormSlots: (slots: PerSessionUIState["activeFormSlots"]) => void;
  setPipelineStatus: (
    status:
      | PerSessionUIState["pipelineStatus"]
      | ((
          prev: PerSessionUIState["pipelineStatus"],
        ) => PerSessionUIState["pipelineStatus"]),
  ) => void;
}

const MAX_POLL_MS = 30 * 60 * 1000;

const TERMINAL: Partial<Record<string, true>> = { completed: true, failed: true, cancelled: true };

function getTarget(slots: PipelineSummarySlots): PipelineRunRequest["target"] {
  const gene_symbol = slots.gene_symbol?.trim() || undefined;
  const disease_name = slots.disease_name?.trim() || undefined;
  const variant_hgvs_p = slots.variant_hgvs_p?.trim() || undefined;
  return gene_symbol || disease_name || variant_hgvs_p
    ? { gene_symbol, disease_name, variant_hgvs_p }
    : undefined;
}

/**
 * Pipeline-specific actions: polling run status from the backend
 * and submitting the pipeline confirm form to start a new run.
 */
export function usePipelineActions({
  pipelineStatus,
  setActiveForm,
  setActiveFormSlots,
  setPipelineStatus,
}: UsePipelineActionsParams) {
  const { message } = App.useApp();
  const { t } = useI18n();
  const [isPipelineSubmitting, setPipelineSubmitting] = useState(false);
  const submitting = useRef(false);
  const runId = pipelineStatus?.runId;
  const shouldPoll = Boolean(runId && !pipelineStatus?.trackingInterrupted && TERMINAL[pipelineStatus?.status ?? ""] !== true);

  useEffect(() => {
    if (!runId || !shouldPoll) return;
    let cancelled = false;
    let consecutiveErrors = 0;
    const interrupt = () => {
      cancelled = true;
      clearTimeout(nextPoll);
      setPipelineStatus((prev) => prev?.runId === runId
        ? { ...prev, trackingInterrupted: true }
        : prev);
    };
    const deadline = setTimeout(interrupt, MAX_POLL_MS);
    let nextPoll: ReturnType<typeof setTimeout>;

    const poll = async () => {
      try {
        const data = await getPipelineStatus(runId);
        if (cancelled) return;
        consecutiveErrors = 0;
        const phases = Object.fromEntries(Object.entries(data.phases).map(([id, phase]) => [id, {
          status: phase.status,
          duration_seconds: phase.duration_seconds,
          ...(id === "acquisition" && phase.error?.code === "model_configuration"
            ? { error: { code: "model_configuration" as const } }
            : {}),
        }]));
        setPipelineStatus((prev) => prev?.runId === runId
          ? { runId, status: data.pipeline_status, phases, errorPhase: data.error_phase }
          : prev);
        if (TERMINAL[data.pipeline_status] === true) {
          clearTimeout(deadline);
          return;
        }
      } catch {
        if (cancelled) return;
        if (++consecutiveErrors >= 10) {
          clearTimeout(deadline);
          interrupt();
          return;
        }
      }
      nextPoll = setTimeout(poll, 2000);
    };
    nextPoll = setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      clearTimeout(nextPoll);
      clearTimeout(deadline);
    };
  }, [runId, shouldPoll, setPipelineStatus]);

  const handlePipelineConfirm = useCallback(
    async (slots: PipelineSummarySlots) => {
      if (slots.source_type === "local") {
        setActiveForm("upload-pdf");
        setActiveFormSlots(slots);
        return;
      }

      if (submitting.current) return;
      submitting.current = true;
      try {
        setPipelineSubmitting(true);
        const body: PipelineRunRequest = {
          source_type: "online",
          mode: "full",
          query: slots.query?.trim() || undefined,
          identifiers: slots.identifiers?.match(/[^,\s]+/g) ?? undefined,
          target: getTarget(slots),
        };
        const response = await startPipelineRun(body);
        setPipelineStatus({ runId: response.processing_run_id, status: response.status });
        setActiveForm(null);
        setActiveFormSlots(null);
      } finally {
        submitting.current = false;
        setPipelineSubmitting(false);
      }
    },
    [
      setActiveForm,
      setActiveFormSlots,
      setPipelineStatus,
    ],
  );

  const handleLocalUploadSubmit = useCallback(
    async (slots: PipelineSummarySlots, file: File) => {
      if (submitting.current) return;
      submitting.current = true;
      try {
        setPipelineSubmitting(true);
        const body: PipelineRunRequest = {
          source_type: "local",
          mode: "full",
          filename: file.name,
          content_base64: await readFileAsBase64(file),
          target: getTarget(slots),
        };
        const response = await startPipelineRun(body);
        const runId = response.processing_run_id;
        setActiveForm(null);
        setActiveFormSlots(null);
        setPipelineStatus({ runId, status: response.status });
      } catch {
        void message.error(t("chat.summary.startError"));
      } finally {
        submitting.current = false;
        setPipelineSubmitting(false);
      }
    },
    [
      message,
      t,
      setActiveForm,
      setActiveFormSlots,
      setPipelineStatus,
    ],
  );

  return {
    handlePipelineConfirm,
    handleLocalUploadSubmit,
    isPipelineSubmitting,
  };
}
