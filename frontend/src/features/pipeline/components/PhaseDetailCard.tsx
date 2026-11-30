
import { useState } from "react";
import { AlertCircle, CheckCircle2, Circle, FileText, Hash, Layers, Loader2 } from "lucide-react";
import { Card } from "antd";
import { Badge } from "@/components/ui/Badge";
import { Skeleton } from "@/components/ui/Skeleton";
import { LivePulse } from "@/components/ui/LivePulse";
import { MetricTile } from "@/components/ui/MetricTile";
import { useI18n } from "@/lib/i18n";
import { useElapsedSeconds } from "@/lib/hooks/useElapsedSeconds";
import { formatDuration, formatTimestamp } from "@/lib/utils/format";
import type { PhaseNode, PhaseStatus, ProcessingStatus } from "../types/pipeline";
import { StandardizationEntityTable } from "./StandardizationEntityTable";

interface TranslationStageSummary {
  status?: string;
  provider?: string | null;
  model?: string | null;
  duration_seconds?: number | null;
  block_coverage?: number | null;
  untranslated_cjk_ratio?: number | null;
  redaction_count?: number;
  terminology_hits?: number;
  terminology_size?: number;
  warnings?: string[];
  error?: string | null;
}

interface PhaseDetailCardProps {
  phaseId: string;
  phase: PhaseStatus;
  index?: number;
  runId?: string;
}

const PHASE_ICON_COLOR: Record<string, React.CSSProperties> = {
  acquisition: { color: "var(--color-text-secondary)", borderBottom: "1px solid var(--color-border)" },
  parsing: { color: "var(--color-text-secondary)", borderBottom: "1px solid var(--color-border)" },
  fact_chain: { color: "var(--color-text-secondary)", borderBottom: "1px solid var(--color-border)" },
  standardization: { color: "var(--color-text-secondary)", borderBottom: "1px solid var(--color-border)" },
};

const DEFAULT_HEADER_STYLE: React.CSSProperties = { borderBottom: "1px solid var(--color-border)" };

const nodeBorderColorBg = (status: ProcessingStatus): React.CSSProperties => {
  switch (status) {
    case "running":
      return { borderColor: "var(--color-running-border)", backgroundColor: "var(--color-running-bg)" };
    case "completed":
      return { borderColor: "var(--color-success-200)", backgroundColor: "var(--color-highlight-green)" };
    case "failed":
      return { borderColor: "var(--color-error-border)", backgroundColor: "var(--color-error-bg)" };
    case "pending":
      return { borderColor: "var(--color-border)", backgroundColor: "var(--color-subtle-bg)" };
    case "skipped":
      return { borderColor: "var(--color-border)", backgroundColor: "var(--color-subtle-bg)" };
    default:
      return { borderColor: "var(--color-border)", backgroundColor: "var(--color-subtle-bg)" };
  }
};

const progressBarBg = (status: ProcessingStatus): string => {
  if (status === "running") return "var(--color-primary-600, #0891b2)";
  if (status === "completed") return "var(--color-success-500, #22c55e)";
  return "var(--color-text-muted)";
};

const PHASE_TITLE_KEYS: Record<string, string> = {
  acquisition: "pipeline.phase.acquisition",
  parsing: "pipeline.phase.parsing",
  fact_chain: "pipeline.phase.extraction",
  standardization: "pipeline.phase.standardization",
};

const PHASE_DESC_KEYS: Record<string, string> = {
  acquisition: "pipeline.phase.acquisitionDesc",
  parsing: "pipeline.phase.parsingDesc",
  fact_chain: "pipeline.phase.extractionDesc",
  standardization: "pipeline.phase.standardizationDesc",
};

function metricValue(summary: Record<string, unknown>, key: string): string {
  const value = summary[key];
  if (typeof value === "number") return value.toLocaleString();
  if (typeof value === "string" && value.trim()) return value;
  return "—";
}

function buildPhaseMetrics(
  phaseId: string,
  summary: Record<string, unknown>,
  t: (key: string) => string,
): Array<{ label: string; value: string; tone?: "default" | "success" | "primary" }> {
  if (phaseId === "acquisition") {
    return [
      { label: t("pipeline.metric.documents"), value: summary.pdf_path ? "1" : "—", tone: "primary" },
      {
        label: t("pipeline.metric.source"),
        value: summary.pre_parsed_by_acquisition ? t("pipeline.metric.preParsed") : t("pipeline.metric.pdf"),
      },
    ];
  }
  if (phaseId === "parsing") {
    return [
      { label: t("pipeline.metric.pages"), value: metricValue(summary, "pages") },
      { label: t("pipeline.metric.blocks"), value: metricValue(summary, "blocks") },
    ];
  }
  if (phaseId === "fact_chain") {
    return [
      { label: t("pipeline.metric.facts"), value: metricValue(summary, "facts"), tone: "primary" },
      { label: t("pipeline.metric.windows"), value: metricValue(summary, "windows") },
    ];
  }
  if (phaseId === "standardization") {
    return [
      { label: t("pipeline.metric.standardized"), value: metricValue(summary, "standardized_count"), tone: "success" },
      { label: t("pipeline.metric.unmapped"), value: metricValue(summary, "unmapped_count") },
    ];
  }
  return [];
}

export function PhaseDetailCard({ phaseId, phase, index = 0, runId }: PhaseDetailCardProps) {
  const { t } = useI18n();
  const titleKey = PHASE_TITLE_KEYS[phaseId];
  const descKey = PHASE_DESC_KEYS[phaseId];
  const title = titleKey ? t(titleKey) : phaseId;
  const subtitle = descKey ? t(descKey) : "";
  const isLive = phase.status === "running";
  const elapsed = useElapsedSeconds(isLive ? phase.started_at : phase.completed_at);
  const duration = phase.duration_seconds ?? (isLive ? elapsed : elapsed);
  const nodes = phase.nodes ?? [];
  const totalNodes = nodes.length;
  const metricEntries = buildPhaseMetrics(phaseId, phase.summary ?? {}, t);
  const [showEntities, setShowEntities] = useState(false);
  const showStandardizationDetails = phaseId === "standardization" && phase.status === "completed" && Boolean(runId);
  const translation = phaseId === "fact_chain" ? readTranslationSummary(phase.summary) : null;

  return (
    <Card
      styles={{ body: { padding: 0 } }}
      className="stagger-in"
      style={{
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        animationDelay: `${index * 70}ms`,
        gridColumn: showStandardizationDetails ? "1 / -1" : undefined,
      }}
    >
      <header
        style={{
          display: "flex",
          alignItems: "flex-start",
          justifyContent: "space-between",
          gap: 12,
          borderBottom: "1px solid var(--color-border)",
          padding: "16px 20px",
          ...(PHASE_ICON_COLOR[phaseId] ?? DEFAULT_HEADER_STYLE),
        }}
      >
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Layers style={{ width: 16, height: 16, color: "var(--color-text-muted)" }} aria-hidden />
            <h3
              style={{
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                fontSize: 16,
                lineHeight: "24px",
                fontWeight: 600,
                letterSpacing: "var(--tracking-title)",
                color: "var(--color-text-strong)",
              }}
            >
              {title}
            </h3>
          </div>
          {subtitle && (
            <p
              style={{
                marginTop: 2,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                fontSize: 13,
                lineHeight: "19px",
                color: "var(--color-text-muted)",
              }}
            >
              {subtitle}
            </p>
          )}
        </div>
        <PhaseStatusBadge status={phase.status} t={t} />
      </header>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${Math.max(1, metricEntries.length + 1)}, minmax(0, 1fr))`,
          gap: 8,
          padding: "16px 20px",
        }}
      >
        <MetricTile
          label={t("pipeline.phase.duration")}
          value={formatDuration(duration)}
          icon={<FileText style={{ width: 12, height: 12 }} aria-hidden />}
        />
        {metricEntries.map((metric) => (
          <MetricTile
            key={metric.label}
            label={metric.label}
            value={metric.value}
            tone={metric.tone}
            icon={<Hash style={{ width: 12, height: 12 }} aria-hidden />}
          />
        ))}
      </div>

      <div style={{ borderTop: "1px solid var(--color-border)", padding: "16px 20px" }}>
        {totalNodes > 0 ? (
          <NodeList nodes={nodes} t={t} />
        ) : phase.summary ? (
          <SummaryBlock summary={phase.summary} />
        ) : isLive ? (
          <EmptyLiveHint phaseId={phaseId} t={t} />
        ) : (
          <p style={{ fontSize: 12, fontStyle: "italic", color: "var(--color-text-muted)" }}>
            {t("pipeline.phase.noDetail")}
          </p>
        )}
        {translation && <TranslationStagePanel translation={translation} t={t} />}
        {showStandardizationDetails && runId && (
          <div style={{ marginTop: 16, paddingTop: 16, borderTop: "1px solid var(--color-border)" }}>
            <button
              type="button"
              onClick={() => setShowEntities((value) => !value)}
              className="ls-pill ls-pill-outline"
              style={{ height: 28, padding: "0 10px", fontSize: 12 }}
            >
              {showEntities
                ? t("pipeline.phase.hideEntities")
                : t("pipeline.phase.showEntities")}
            </button>
            {showEntities && <StandardizationEntityTable runId={runId} />}
          </div>
        )}
      </div>

      <footer
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          borderTop: "1px solid var(--color-border)",
          backgroundColor: "transparent",
          padding: "10px 20px",
          fontSize: 12,
          lineHeight: "16px",
          fontFamily: "var(--font-mono, monospace)",
          fontVariantNumeric: "tabular-nums",
          color: "var(--color-text-muted)",
        }}
      >
        <span>{t("pipeline.phase.started")} {formatTimestamp(phase.started_at)}</span>
        {phase.completed_at && <span>{t("pipeline.phase.done")} {formatTimestamp(phase.completed_at)}</span>}
      </footer>

      {phase.error && (
        <div
          style={{
            borderTop: "1px solid var(--color-error-border)",
            backgroundColor: "var(--color-error-bg)",
            padding: "8px 16px",
            fontSize: 12,
            color: "var(--color-error-text)",
          }}
        >
          <AlertCircle style={{ marginRight: 4, display: "inline", width: 12, height: 12 }} aria-hidden />
          {stringifyError(phase.error, t("pipeline.phase.unknownError"))}
        </div>
      )}
    </Card>
  );
}

type TFn = (key: string, params?: Record<string, string>) => string;

function PhaseStatusBadge({ status, t }: { status: ProcessingStatus; t: TFn }) {
  if (status === "running") {
    return (
      <span
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
          borderRadius: 9999,
          backgroundColor: "var(--color-card-bg)",
          padding: "2px 8px",
          fontSize: 12,
          fontWeight: 500,
          color: "var(--color-primary-700, var(--color-primary-700))",
          border: "1px solid var(--color-running-border)",
        }}
      >
        <LivePulse tone="primary" />
        {t("pipeline.phase.running")}
      </span>
    );
  }
  if (status === "completed") {
    return <Badge variant="success">{t("pipeline.phase.completed")}</Badge>;
  }
  if (status === "failed") {
    return <Badge variant="error">{t("pipeline.phase.failed")}</Badge>;
  }
  if (status === "skipped") {
    return <Badge variant="default">{t("pipeline.phase.skipped")}</Badge>;
  }
  return <Badge variant="default">{t("pipeline.phase.pending")}</Badge>;
}

function NodeList({ nodes, t }: { nodes: PhaseNode[]; t: TFn }) {
  return (
    <ul style={{ display: "flex", flexDirection: "column", gap: 6 }} aria-label={t("pipeline.phase.subnodes")}>
      {nodes.map((node) => (
        <NodeRow key={node.node_id} node={node} />
      ))}
    </ul>
  );
}

function NodeRow({ node }: { node: PhaseNode }) {
  const elapsed = useElapsedSeconds(
    node.status === "running" ? node.started_at : node.completed_at,
  );
  const duration = node.duration_seconds ?? elapsed;
  const progressPct =
    node.progress != null
      ? Math.min(100, Math.max(0, node.progress * 100))
      : node.status === "completed"
        ? 100
        : 0;

  return (
    <li
      style={{
        borderRadius: 6,
        border: "1px solid",
        padding: "6px 10px",
        transition: "color 150ms, background-color 150ms",
        ...nodeBorderColorBg(node.status),
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <NodeStatusIcon status={node.status} />
        <span
          style={{
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
            fontSize: 12,
            fontWeight: 500,
            color: "var(--color-code-text)",
          }}
        >
          {node.label}
        </span>
        {node.count != null && node.count > 0 && (
          <span
            style={{
              marginLeft: "auto",
              borderRadius: 4,
              backgroundColor: "var(--color-card-bg)",
              padding: "2px 6px",
              fontFamily: "var(--font-mono, monospace)",
              fontSize: 12,
              fontVariantNumeric: "tabular-nums",
              color: "var(--color-text-strong)",
            }}
          >
            {node.count.toLocaleString()}
          </span>
        )}
        <span
          style={{
            fontFamily: "var(--font-mono, monospace)",
            fontSize: 12,
            fontVariantNumeric: "tabular-nums",
            color: "var(--color-text-secondary)",
          }}
        >
          {formatDuration(duration)}
        </span>
      </div>
      {(node.status === "running" || node.progress != null) && (
        <div
          style={{
            marginTop: 4,
            height: 2,
            overflow: "hidden",
            borderRadius: 9999,
            backgroundColor: "var(--color-card-bg)",
          }}
        >
          <div
            className={node.status === "running" ? "progress-stripe" : undefined}
            style={{
              height: "100%",
              borderRadius: 9999,
              transition: "width 500ms",
              backgroundColor: progressBarBg(node.status),
              width: `${progressPct}%`,
            }}
          />
        </div>
      )}
    </li>
  );
}

function NodeStatusIcon({ status }: { status: ProcessingStatus }) {
  if (status === "running")
    return <Loader2 className="spin" style={{ width: 14, height: 14, flexShrink: 0, color: "var(--color-primary-600, var(--color-primary-600))" }} aria-hidden />;
  if (status === "completed")
    return <CheckCircle2 style={{ width: 14, height: 14, flexShrink: 0, color: "var(--color-success-600)" }} aria-hidden />;
  if (status === "failed")
    return <AlertCircle style={{ width: 14, height: 14, flexShrink: 0, color: "var(--color-error-text)" }} aria-hidden />;
  return <Circle style={{ width: 14, height: 14, flexShrink: 0, color: "var(--color-text-muted)" }} aria-hidden />;
}

function readTranslationSummary(summary?: Record<string, unknown> | null): TranslationStageSummary | null {
  const raw = summary?.translation;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  return raw as TranslationStageSummary;
}

function translationStatusColor(status: string | undefined): string {
  if (status === "completed") return "var(--color-success-text)";
  if (status === "failed") return "var(--color-error-text)";
  return "var(--color-text-secondary)";
}

function TranslationStagePanel({
  translation,
  t,
}: {
  translation: TranslationStageSummary;
  t: TFn;
}) {
  const status = translation.status ?? "unknown";
  const warnings = translation.warnings ?? [];
  const coverage =
    translation.block_coverage == null
      ? "—"
      : `${Math.round(translation.block_coverage * 100)}%`;
  const cjkResidue =
    translation.untranslated_cjk_ratio == null
      ? "—"
      : `${Math.round(translation.untranslated_cjk_ratio * 100)}%`;
  return (
    <div
      style={{
        marginTop: 12,
        borderTop: "1px solid var(--color-border)",
        paddingTop: 12,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <span style={{ fontSize: 13, fontWeight: 600, color: "var(--color-text-strong)" }}>
          {t("pipeline.translation.title")}
        </span>
        <span
          style={{
            borderRadius: 999,
            border: `1px solid ${translationStatusColor(status)}`,
            padding: "1px 8px",
            fontSize: 11,
            fontWeight: 500,
            color: translationStatusColor(status),
          }}
        >
          {t(`pipeline.translation.status.${status}`)}
        </span>
        <span style={{ marginLeft: "auto", fontSize: 11, color: "var(--color-text-muted)" }}>
          {[translation.provider, translation.model].filter(Boolean).join(" · ")}
          {translation.duration_seconds != null
            ? ` · ${translation.duration_seconds.toFixed(1)}s`
            : ""}
        </span>
      </div>
      <div
        style={{
          marginTop: 8,
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(110px, 1fr))",
          gap: 6,
          fontSize: 11,
          color: "var(--color-text-secondary)",
        }}
      >
        <span>{t("pipeline.translation.coverage")}: <strong style={{ color: "var(--color-code-text)" }}>{coverage}</strong></span>
        <span>{t("pipeline.translation.cjkResidue")}: <strong style={{ color: "var(--color-code-text)" }}>{cjkResidue}</strong></span>
        <span>{t("pipeline.translation.redactions")}: <strong style={{ color: "var(--color-code-text)" }}>{(translation.redaction_count ?? 0).toLocaleString()}</strong></span>
        <span>{t("pipeline.translation.glossary")}: <strong style={{ color: "var(--color-code-text)" }}>{translation.terminology_hits ?? 0}/{translation.terminology_size ?? 0}</strong></span>
      </div>
      {translation.error ? (
        <p style={{ margin: "8px 0 0", fontSize: 11, color: "var(--color-error-text)" }}>
          {translation.error}
        </p>
      ) : warnings.length > 0 ? (
        <p style={{ margin: "8px 0 0", fontSize: 11, color: "var(--color-warning-text)" }}>
          {t("pipeline.translation.warnings", { count: String(warnings.length) })}
        </p>
      ) : null}
    </div>
  );
}

function SummaryBlock({ summary }: { summary: Record<string, unknown> }) {
  const entries = Object.entries(summary)
    .filter(([, value]) => ["string", "number", "boolean"].includes(typeof value))
    .slice(0, 6);
  if (entries.length === 0) return null;
  return (
    <dl
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 1fr) auto",
        gap: "4px 12px",
        fontSize: 12,
      }}
    >
      {entries.map(([k, v]) => (
        <div
          key={k}
          style={{
            display: "flex",
            alignItems: "baseline",
            justifyContent: "space-between",
            gap: 8,
            minWidth: 0,
          }}
        >
          <dt
            style={{
              minWidth: 0,
              overflowWrap: "anywhere",
              color: "var(--color-text-secondary)",
            }}
          >
            {k.replace(/_/g, " ")}
          </dt>
          <dd
            style={{
              margin: 0,
              maxWidth: "60%",
              overflowWrap: "anywhere",
              textAlign: "right",
              fontFamily: "var(--font-mono, monospace)",
              fontVariantNumeric: "tabular-nums",
              color: "var(--color-code-text)",
            }}
          >
            {typeof v === "number" ? v.toLocaleString() : String(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function EmptyLiveHint({ phaseId, t }: { phaseId: string; t: TFn }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--color-text-secondary)" }}>
      <Skeleton variant="line" width={128} height={8} />
      <Skeleton variant="line" width={80} height={8} />
      <span style={{ marginLeft: "auto", fontStyle: "italic", color: "var(--color-text-muted)" }}>
        {t("pipeline.phase.preparing", { phase: phaseId.replace("_", " ") })}
      </span>
    </div>
  );
}

function stringifyError(err: unknown, fallback: string): string {
  if (typeof err === "string") return err;
  if (err && typeof err === "object") {
    const m = (err as { message?: unknown }).message;
    if (typeof m === "string") return m;
    try {
      return JSON.stringify(err);
    } catch {
      return fallback;
    }
  }
  return fallback;
}

export function PhaseDetailCardSkeleton({ index = 0 }: { index?: number }) {
  return (
    <Card
      styles={{ body: { padding: 0 } }}
      className="stagger-in"
      style={{ display: "flex", flexDirection: "column", overflow: "hidden", animationDelay: `${index * 70}ms` }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "flex-start",
          justifyContent: "space-between",
          borderBottom: "1px solid var(--color-bg-muted)",
          padding: "12px 16px",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <Skeleton width={144} height={12} />
          <Skeleton width={192} height={8} />
        </div>
        <Skeleton variant="pill" width={64} />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8, padding: "12px 16px" }}>
        <Skeleton variant="block" height={48} />
        <Skeleton variant="block" height={48} />
        <Skeleton variant="block" height={48} />
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, borderTop: "1px solid var(--color-bg-muted)", padding: "12px 16px" }}>
        <Skeleton width="100%" height={12} />
        <Skeleton width="83%" height={12} />
        <Skeleton width="67%" height={12} />
      </div>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          borderTop: "1px solid var(--color-bg-muted)",
          backgroundColor: "var(--color-subtle-bg)",
          padding: "8px 16px",
        }}
      >
        <Skeleton width={128} height={8} />
        <Skeleton width={80} height={8} />
      </div>
    </Card>
  );
}
