import { useState } from "react";
import type { CSSProperties } from "react";
import { Link } from "react-router-dom";
import type { ChatPipelineStatus } from "../chatConfig";
import { Badge } from "@/components/ui/Badge";
import { LivePulse } from "@/components/ui/LivePulse";
import { useI18n } from "@/lib/i18n";
import {
  Check,
  Circle,
  CircleX,
  SkipForward,
} from "lucide-react";

const STATUS_KEYS: Record<string, string> = {
  queued: "chat.status.queued",
  running: "chat.status.running",
  completed: "chat.status.completed",
  failed: "chat.status.failed",
  cancelled: "chat.status.cancelled",
};

interface PhaseMeta {
  id: string;
  labelKey: string;
  descKey: string;
}

const PHASES: PhaseMeta[] = [
  { id: "acquisition", labelKey: "chat.phase.acquisition", descKey: "chat.phase.acquisitionDesc" },
  { id: "parsing", labelKey: "chat.phase.parsing", descKey: "chat.phase.parsingDesc" },
  { id: "fact_chain", labelKey: "chat.phase.extraction", descKey: "chat.phase.extractionDesc" },
  { id: "standardization", labelKey: "chat.phase.standardization", descKey: "chat.phase.standardizationDesc" },
];

const PHASE_STATUS_STYLES: Record<string, CSSProperties> = {
  pending: { backgroundColor: "var(--color-bg)", color: "var(--color-text-secondary)", borderColor: "var(--color-border)" },
  running: { backgroundColor: "var(--color-running-bg)", color: "var(--color-running-text)", borderColor: "var(--color-running-border)" },
  completed: { backgroundColor: "var(--color-highlight-green)", color: "var(--color-success-text)", borderColor: "var(--color-success-200)" },
  failed: { backgroundColor: "var(--color-error-bg)", color: "var(--color-error-text)", borderColor: "var(--color-error-border)" },
  not_run: { backgroundColor: "var(--color-bg)", color: "var(--color-text-muted)", borderColor: "var(--color-border)" },
};

function PhaseIcon({ status }: { status: string }) {
  const { t } = useI18n();
  switch (status) {
    case "completed":
      return <Check style={{ width: 14, height: 14 }} />;
    case "running":
      return <LivePulse tone="primary" label={t("chat.status.phaseRunning")} />;
    case "failed":
      return <CircleX style={{ width: 14, height: 14 }} />;
    case "not_run":
      return <SkipForward style={{ width: 14, height: 14 }} />;
    default:
      return <Circle style={{ width: 14, height: 14 }} />;
  }
}

/** Shows the last reported run status and phase outcomes. */
export function PipelineStatusCard({
  runId,
  status: reportedStatus,
  phases,
  errorPhase,
  trackingInterrupted,
}: ChatPipelineStatus) {
  const { t } = useI18n();
  const [copyState, setCopyState] = useState<"idle" | "copied" | "error">("idle");
  const status = reportedStatus === "accepted" || reportedStatus === "pending" ? "queued" : reportedStatus;
  const isRunning = status === "running" && !trackingInterrupted;
  const badgeVariant = trackingInterrupted ? "default"
    : status === "failed" ? "error"
    : status === "completed" ? "success"
    : isRunning ? "info" : "default";
  const failedIndex = PHASES.findIndex((p) => phases?.[p.id]?.status === "failed");
  // The API uses one-based execution stage numbers; 0 is unknown.
  const ordinal = (errorPhase ?? 0) - 1;
  const fallbackIndex = PHASES[ordinal] ? ordinal : -1;
  const failureIndex = status === "failed" ? (failedIndex >= 0 ? failedIndex : fallbackIndex) : -1;
  const failedPhase = PHASES[failureIndex];
  const modelConfigurationFailure = failedPhase?.id === "acquisition" && phases?.acquisition?.error?.code === "model_configuration";

  const copyRunId = async () => {
    try {
      await navigator.clipboard.writeText(runId);
      setCopyState("copied");
    } catch {
      setCopyState("error");
    }
  };

  const runningPhase = PHASES.find((p) => phases?.[p.id]?.status === "running");
  const hint = trackingInterrupted
    ? t("chat.status.trackingInterrupted")
    : status === "failed"
      ? t(modelConfigurationFailure ? "chat.status.modelConfiguration" : "chat.status.runFailed")
      : status === "completed"
        ? t("chat.status.allFinished")
        : status === "cancelled"
          ? t("chat.status.runCancelled")
          : status === "queued"
            ? t("chat.status.waitingToStart")
            : isRunning && runningPhase
              ? t("chat.status.nowPhase", { desc: t(runningPhase.descKey) })
              : undefined;

  const completedCount = PHASES.filter(
    (p) => phases?.[p.id]?.status === "completed",
  ).length;
  const progressPct = status === "completed" ? 100 : Math.round((completedCount / PHASES.length) * 100);

  const barColor =
    status === "failed"
      ? "var(--color-error-text)"
      : status === "completed"
        ? "var(--color-success-500)"
        : undefined;

  return (
    <div style={{
      width: "100%",
      maxWidth: 448,
      overflow: "hidden",
      borderRadius: "var(--radius-deco)",
      border: "1px solid var(--color-border)",
      backgroundColor: "var(--color-surface)",
    }}>
      {/* Header: run id + status */}
      <div style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 12,
        borderBottom: "1px solid var(--color-bg-muted)",
        padding: "10px 16px",
      }}>
        <div style={{ display: "flex", minWidth: 0, alignItems: "center", gap: 8 }}>
          <span style={{
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
            fontFamily: "var(--font-mono)",
            fontSize: 12,
            color: "var(--color-text-muted)",
          }} title={runId}>
            {runId}
          </span>
          {isRunning && <LivePulse tone="primary" />}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Badge variant={badgeVariant}>
            {t(trackingInterrupted ? "chat.status.trackingPaused" : (STATUS_KEYS[status] ?? "chat.status.unknown"))}
          </Badge>
        </div>
      </div>

      {/* Phases */}
      <div style={{ padding: "12px 16px 0" }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
          {PHASES.map((phase, i) => {
            const phaseData = phases?.[phase.id];
            const reportedPhase = phaseData?.status ?? "pending";
            const phaseStatus = i === failureIndex ? "failed"
              : reportedPhase === "skipped" || (failureIndex >= 0 && i > failureIndex && reportedPhase === "pending") ? "not_run"
              : reportedPhase;
            const duration = phaseData?.duration_seconds;

            return (
              <div key={phase.id} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    borderRadius: 9999,
                    border: "1px solid",
                    padding: "4px 10px",
                    fontSize: 12,
                    fontWeight: 500,
                    transition: "color 150ms, background-color 150ms",
                    ...(PHASE_STATUS_STYLES[phaseStatus] ?? PHASE_STATUS_STYLES.pending),
                  }}
                  title={t(phase.descKey)}
                >
                  <PhaseIcon status={phaseStatus === "running" && !isRunning ? "pending" : phaseStatus} />
                  <span>{t(phase.labelKey)}</span>
                  {phaseStatus === "failed" && <span>· {t("chat.status.failed")}</span>}
                  {phaseStatus === "not_run" && <span>· {t("chat.status.notRun")}</span>}
                  {typeof duration === "number" && (
                    <span style={{ opacity: 0.6 }}>
                      {duration.toFixed(0)}s
                    </span>
                  )}
                </div>
                {i < PHASES.length - 1 && (
                  <div style={{ width: 8, height: 1, backgroundColor: "var(--color-border)" }} aria-hidden="true" />
                )}
              </div>
            );
          })}
        </div>

        {/* Progress bar */}
        <div
          style={{
            marginTop: 12,
            height: 4,
            width: "100%",
            overflow: "hidden",
            borderRadius: 9999,
            backgroundColor: "var(--color-bg-muted)",
          }}
          role="progressbar"
          aria-valuenow={progressPct}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className={isRunning ? "progress-stripe" : undefined}
            style={{
              height: "100%",
              borderRadius: 9999,
              transition: "width 500ms ease-out, background-color 150ms ease-out",
              width: `${progressPct}%`,
              ...(barColor
                ? { backgroundColor: barColor }
                : {
                    backgroundColor: "var(--color-primary-500)",
                  }),
            }}
          />
        </div>

        {hint && <p role="status" style={{ margin: "8px 0", fontSize: 12, color: "var(--color-text-secondary)" }}>
          {failedPhase && <><strong>{t("chat.status.failedPhase", { phase: t(failedPhase.labelKey) })}</strong>{" "}</>}
          {hint}
        </p>}
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center", padding: "8px 0 12px", fontSize: 12 }}>
          <Link to={`/pipeline/${encodeURIComponent(runId)}`}>{t("chat.status.viewRun")}</Link>
          <button type="button" onClick={copyRunId}>{t("chat.status.copyRunId")}</button>
          {copyState === "copied" && <span role="status">{t("chat.status.copied")}</span>}
          {copyState === "error" && <span role="status" style={{ overflowWrap: "anywhere" }}>{t("chat.status.copyFailed", { runId })}</span>}
        </div>
      </div>
    </div>
  );
}
