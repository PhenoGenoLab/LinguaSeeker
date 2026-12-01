import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, Copy, FileText, Loader2 } from "lucide-react";
import { App } from "antd";
import { Badge } from "@/components/ui/Badge";
import { LivePulse } from "@/components/ui/LivePulse";
import { useI18n } from "@/lib/i18n";
import { useElapsedSeconds } from "@/lib/hooks/useElapsedSeconds";
import { formatDuration, formatRelative, formatTimestamp } from "@/lib/utils/format";
import type { PipelineRunSummary, ProcessingStatus } from "../types/pipeline";
import { startPipelineRun } from "../services/pipeline";

interface RunListItemProps {
  run: PipelineRunSummary;
  index: number;
  selected?: boolean;
  onToggleSelected?: () => void;
  onArchive?: (archived: boolean) => Promise<void>;
  onCancel?: () => Promise<void>;
}

const STATUS_TONE: Record<
  ProcessingStatus,
  "default" | "info" | "success" | "error" | "warning"
> = {
  pending: "default",
  running: "info",
  completed: "success",
  failed: "error",
  skipped: "default",
};

const PULSE_TONE: Record<
  ProcessingStatus,
  "primary" | "success" | "warning" | "error" | "neutral"
> = {
  pending: "neutral",
  running: "primary",
  completed: "success",
  failed: "error",
  skipped: "neutral",
};

const statusDotColor = (status: ProcessingStatus): string => {
  switch (status) {
    case "completed":
      return "var(--color-success-600)";
    case "failed":
      return "var(--color-error-text)";
    case "running":
      return "var(--color-primary-600)";
    default:
      return "var(--color-text-muted)";
  }
};

const progressBarBg = (
  isLive: boolean,
  status: ProcessingStatus,
): string => {
  if (isLive) return "var(--color-primary-600, #0891b2)";
  if (status === "completed") return "var(--color-success-500, #22c55e)";
  if (status === "failed") return "var(--color-error-text)";
  return "var(--color-text-muted)";
};

export function RunListItem({
  run,
  index,
  selected = false,
  onToggleSelected,
  onArchive,
  onCancel,
}: RunListItemProps) {
  const { t } = useI18n();
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [copied, setCopied] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [archiving, setArchiving] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const isLive = run.pipeline_status === "running" || run.pipeline_status === "pending";
  const liveElapsed = useElapsedSeconds(isLive ? run.started_at : undefined);
  const terminalDuration =
    run.started_at && run.completed_at
      ? (new Date(run.completed_at).getTime() - new Date(run.started_at).getTime()) / 1000
      : null;

  const completedPhases = run.completed_phases ?? 0;
  const totalPhases = run.total_phases ?? 4;
  const progress = Math.min(100, Math.max(0, (completedPhases / totalPhases) * 100));

  const durationSeconds = run.elapsed_seconds ?? (isLive ? liveElapsed : terminalDuration);

  const STATUS_LABEL: Record<ProcessingStatus, string> = {
    pending: t("pipeline.status.pending"),
    running: t("pipeline.status.running"),
    completed: t("pipeline.status.completed"),
    failed: t("pipeline.status.failed"),
    skipped: t("pipeline.status.skipped"),
  };

  async function handleArchive(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (!onArchive) return;
    setArchiving(true);
    try {
      await onArchive(!run.archived_at);
    } finally {
      setArchiving(false);
    }
  }

  async function handleCancel(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (!onCancel) return;
    setCancelling(true);
    try {
      await onCancel();
    } finally {
      setCancelling(false);
    }
  }

  async function handleRetryPhase(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    const targetPhase = run.error_phase ?? Math.min((run.completed_phases ?? 0) + 1, 4);
    setRetrying(true);
    try {
      const response = await startPipelineRun({
        source_type: "online",
        mode: "phase",
        processing_run_id: run.processing_run_id,
        target_phase: targetPhase,
      });
      message.success(t("pipeline.history.retryStarted", { phase: String(targetPhase) }));
      navigate(`/pipeline/${response.processing_run_id}`);
    } catch {
      message.error(t("pipeline.history.retryFailed"));
    } finally {
      setRetrying(false);
    }
  }

  async function handleCopy(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(run.processing_run_id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    } catch {
      setCopied(false);
    }
  }

  return (
      <Link
        to={`/pipeline/${run.processing_run_id}`}
        className={`rli-link stagger-in`}
        style={{ animationDelay: `${Math.min(index, 12) * 40}ms` }}
      >
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
          {!isLive && onToggleSelected && (
            <input
              type="checkbox"
              checked={selected}
              onClick={(event) => {
                event.preventDefault();
                event.stopPropagation();
                onToggleSelected();
              }}
              onChange={() => undefined}
              aria-label={t("pipeline.history.selectRun", { id: run.processing_run_id })}
              style={{ marginTop: 8, flexShrink: 0, cursor: "pointer" }}
            />
          )}
          <div style={{ marginTop: 4, display: "flex", width: 24, flexShrink: 0, justifyContent: "center" }}>
            {isLive ? (
              <LivePulse tone={PULSE_TONE[run.pipeline_status]} label={run.pipeline_status} />
            ) : (
              <span
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: "50%",
                  backgroundColor: statusDotColor(run.pipeline_status),
                }}
                aria-hidden
              />
            )}
          </div>

          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <div style={{ display: "flex", minWidth: 0, alignItems: "center", gap: 8 }}>
                <FileText style={{ width: 14, height: 14, flexShrink: 0, color: "var(--color-text-muted)" }} aria-hidden />
                <span
                  style={{
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                    fontFamily: "var(--font-mono, monospace)",
                    fontSize: 13,
                    fontWeight: 500,
                    letterSpacing: "-0.025em",
                    color: "var(--color-text)",
                  }}
                  title={run.processing_run_id}
                >
                  {run.processing_run_id}
                </span>
                <button
                  type="button"
                  onClick={handleCopy}
                  aria-label={t("pipeline.copyRunId")}
                  className="rli-copy-btn"
                >
                  {copied ? (
                    <Check style={{ width: 14, height: 14, color: "var(--color-success-600)" }} />
                  ) : (
                    <Copy style={{ width: 14, height: 14 }} />
                  )}
                </button>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                {(run.duplicate_count ?? 1) > 1 && (
                  <span
                    title={t("pipeline.history.duplicateCount", {
                      count: String(run.duplicate_count),
                    })}
                    style={{
                      borderRadius: 999,
                      backgroundColor: "var(--color-bg-muted)",
                      padding: "1px 7px",
                      fontSize: 11,
                      color: "var(--color-text-muted)",
                    }}
                  >
                    ×{run.duplicate_count}
                  </span>
                )}
                <Badge variant={STATUS_TONE[run.pipeline_status]}>
                  {STATUS_LABEL[run.pipeline_status]}
                </Badge>
                {run.archived_at && (
                  <span
                    style={{
                      borderRadius: 999,
                      backgroundColor: "var(--color-bg-muted)",
                      padding: "1px 7px",
                      fontSize: 11,
                      color: "var(--color-text-muted)",
                    }}
                  >
                    {t("pipeline.history.archived")}
                  </span>
                )}
                {onCancel && isLive && (
                  <button
                    type="button"
                    onClick={(e) => void handleCancel(e)}
                    disabled={cancelling}
                    style={{
                      border: "1px solid var(--color-error-border)",
                      borderRadius: 999,
                      padding: "1px 8px",
                      background: "var(--color-error-bg)",
                      color: "var(--color-error-text)",
                      fontSize: 11,
                      cursor: cancelling ? "wait" : "pointer",
                    }}
                  >
                    {t("pipeline.history.cancel")}
                  </button>
                )}
                {onArchive && !isLive && (
                  <button
                    type="button"
                    onClick={(e) => void handleArchive(e)}
                    disabled={archiving}
                    style={{
                      border: "1px solid var(--color-border)",
                      borderRadius: 999,
                      padding: "1px 8px",
                      background: "var(--color-surface)",
                      color: "var(--color-text-secondary)",
                      fontSize: 11,
                      cursor: archiving ? "wait" : "pointer",
                    }}
                  >
                    {run.archived_at
                      ? t("pipeline.history.unarchive")
                      : t("pipeline.history.archive")}
                  </button>
                )}
                {run.pipeline_status === "failed" && (
                  <button
                    type="button"
                    onClick={(e) => void handleRetryPhase(e)}
                    disabled={retrying}
                    style={{
                      border: "1px solid var(--color-border)",
                      borderRadius: 999,
                      padding: "1px 8px",
                      background: "var(--color-surface)",
                      color: "var(--color-primary-700)",
                      fontSize: 11,
                      cursor: retrying ? "wait" : "pointer",
                    }}
                  >
                    {t("pipeline.history.retryPhase", {
                      phase: String(run.error_phase ?? Math.min((run.completed_phases ?? 0) + 1, 4)),
                    })}
                  </button>
                )}
              </div>
            </div>

            {run.title && (
              <p
                style={{
                  marginTop: 6,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  fontSize: 12,
                  color: "var(--color-text-strong)",
                }}
                title={run.title}
              >
                {run.title}
              </p>
            )}
            {run.current_phase && isLive && (
              <p style={{ marginTop: 4, fontSize: 12, color: "var(--color-primary-700, var(--color-primary-700))" }}>
                <Loader2 style={{ marginRight: 4, display: "inline", width: 12, height: 12 }} className="spin" />
                {run.current_phase}
              </p>
            )}

            <div
              style={{
                marginTop: 10,
                display: "flex",
                alignItems: "center",
                gap: 12,
                fontSize: 12,
                color: "var(--color-text-secondary)",
              }}
            >
              <span style={{ fontFamily: "var(--font-mono, monospace)", fontVariantNumeric: "tabular-nums" }}>
                {formatRelative(run.started_at)}
              </span>
              <span style={{ color: "var(--color-text-muted)" }}>·</span>
              <span style={{ fontFamily: "var(--font-mono, monospace)", fontVariantNumeric: "tabular-nums" }}>
                {formatDuration(durationSeconds)}
              </span>
              <span
                style={{
                  marginLeft: "auto",
                  fontFamily: "var(--font-mono, monospace)",
                  fontSize: 12,
                  fontVariantNumeric: "tabular-nums",
                  color: "var(--color-text-muted)",
                }}
              >
                {completedPhases}/{totalPhases} {t("pipeline.phases")}
              </span>
            </div>

            <div
              style={{
                marginTop: 6,
                height: 4,
                overflow: "hidden",
                borderRadius: 9999,
                backgroundColor: "var(--color-bg-muted)",
              }}
            >
              <div
                className={isLive ? "progress-stripe" : undefined}
                style={{
                  height: "100%",
                  borderRadius: 9999,
                  transition: "width 500ms ease-out",
                  backgroundColor: progressBarBg(isLive, run.pipeline_status),
                  width: `${progress}%`,
                }}
              />
            </div>

            <div className="rli-reveal" style={{ marginTop: 4 }}>
              {t("pipeline.started")} {formatTimestamp(run.started_at)}
              {run.completed_at && ` · ${t("pipeline.completedAt")} ${formatTimestamp(run.completed_at)}`}
            </div>
          </div>
        </div>
      </Link>
  );
}
