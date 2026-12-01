import { useMemo, useState } from "react";
import { Button, Empty, Input, Select, Spin, Tag } from "antd";
import { useI18n } from "@/lib/i18n";
import { usePipelineAuditEvents } from "../hooks/usePipelineAuditEvents";
import type { PipelineAuditEvent } from "../types/audit";

const PHASE_LABEL_KEYS: Record<string, string> = {
  run: "audit.pipelineEvents.kind.run",
  acquisition: "pipeline.phase.acquisition",
  parsing: "pipeline.phase.parsing",
  fact_chain: "pipeline.phase.extraction",
  standardization: "pipeline.phase.standardization",
  translation: "pipeline.translation.title",
};

const STATUS_COLORS: Record<string, string> = {
  completed: "var(--color-success-700)",
  failed: "var(--color-error-text)",
  running: "var(--color-primary-700)",
  pending: "var(--color-text-secondary)",
  skipped: "var(--color-text-muted)",
  not_needed: "var(--color-text-secondary)",
  unknown: "var(--color-text-muted)",
};

function formatTime(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function eventMatchesKind(event: PipelineAuditEvent, kind: string): boolean {
  if (kind === "all") return true;
  if (kind === "translation") return event.kind === "translation";
  if (kind === "phase") return event.kind === "phase";
  return event.kind === "run";
}

function EventRow({ event, t }: { event: PipelineAuditEvent; t: (key: string, params?: Record<string, unknown>) => string }) {
  const phaseKey = PHASE_LABEL_KEYS[event.phase] ?? "pipeline.phase.extraction";
  const statusColor = STATUS_COLORS[event.status] ?? "var(--color-text-secondary)";
  const modelFacts = [event.provider, event.model].filter(Boolean).join(" · ");
  return (
    <div style={{
      display: "grid",
      gridTemplateColumns: "160px minmax(0, 1fr)",
      gap: 12,
      padding: "10px 0",
      borderBottom: "1px solid var(--color-border)",
      fontSize: 12,
    }}>
      <div style={{ color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}>
        <div>{formatTime(event.completed_at ?? event.started_at)}</div>
        <div>{event.duration_seconds != null ? `${event.duration_seconds.toFixed(1)}s` : "—"}</div>
      </div>
      <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
        <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
          <Tag color="default">{t(`audit.pipelineEvents.kind.${event.kind}`)}</Tag>
          <Tag color="blue">{t(phaseKey)}</Tag>
          <Tag style={{ color: statusColor, borderColor: statusColor }}>{event.status}</Tag>
          {event.title && (
            <span style={{ color: "var(--color-text-strong)", fontWeight: 500, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>
              {event.title}
            </span>
          )}
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, color: "var(--color-text-secondary)" }}>
          {modelFacts && <span>{modelFacts}</span>}
          {event.prompt_version && <span>{t("audit.pipelineEvents.prompt")}: {event.prompt_version}</span>}
          {event.source_hash && (
            <span style={{ fontFamily: "var(--font-mono)" }}>
              {t("audit.pipelineEvents.hash")}: {event.source_hash.slice(0, 12)}
            </span>
          )}
          {event.artifact_paths.length > 0 && (
            <details>
              <summary style={{ cursor: "pointer" }}>
                {t("audit.pipelineEvents.artifacts", { count: String(event.artifact_paths.length) })}
              </summary>
              <div style={{ marginTop: 4, display: "flex", flexDirection: "column", gap: 2, fontFamily: "var(--font-mono)", wordBreak: "break-all" }}>
                {event.artifact_paths.map((path) => <span key={path}>{path}</span>)}
              </div>
            </details>
          )}
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}>
          <span>run={event.processing_run_id.slice(0, 8)}</span>
          <span>doc={event.source_document_id.slice(0, 8)}</span>
        </div>
        {event.error_message && (
          <div style={{ color: "var(--color-error-text)" }}>{event.error_message}</div>
        )}
      </div>
    </div>
  );
}

/** Derived pipeline + translation timeline with run/document filters. */
export function PipelineAuditTimeline() {
  const { t } = useI18n();
  const [runInput, setRunInput] = useState("");
  const [documentInput, setDocumentInput] = useState("");
  const [runFilter, setRunFilter] = useState("");
  const [documentFilter, setDocumentFilter] = useState("");
  const [kindFilter, setKindFilter] = useState("all");

  const query = usePipelineAuditEvents({
    processing_run_id: runFilter || undefined,
    source_document_id: documentFilter || undefined,
    limit: 200,
  });
  const events = useMemo(
    () => (query.data?.items ?? []).filter((event) => eventMatchesKind(event, kindFilter)),
    [kindFilter, query.data?.items],
  );

  const applyFilters = () => {
    setRunFilter(runInput.trim());
    setDocumentFilter(documentInput.trim());
  };

  return (
    <section style={{ marginTop: 12 }}>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12, marginBottom: 8 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, fontWeight: 600, color: "var(--color-text-strong)" }}>
            {t("audit.pipelineEventsTitle")}
          </h2>
          <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--color-text-muted)" }}>
            {t("audit.pipelineEventsDesc")}
          </p>
        </div>
        <span style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
          {t("audit.pipelineEvents.count", { count: String(events.length) })}
        </span>
      </div>
      <div style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        gap: 8,
        borderRadius: "var(--radius-panel)",
        border: "1px solid var(--color-border)",
        backgroundColor: "var(--color-surface)",
        padding: "10px 16px",
        marginBottom: 8,
      }}>
        <Input
          allowClear
          value={runInput}
          onChange={(event) => setRunInput(event.target.value)}
          onPressEnter={applyFilters}
          placeholder={t("audit.pipelineEvents.runFilter")}
          style={{ width: 260 }}
        />
        <Input
          allowClear
          value={documentInput}
          onChange={(event) => setDocumentInput(event.target.value)}
          onPressEnter={applyFilters}
          placeholder={t("audit.pipelineEvents.documentFilter")}
          style={{ width: 300 }}
        />
        <Select
          value={kindFilter}
          onChange={setKindFilter}
          style={{ width: 150 }}
          options={[
            { value: "all", label: t("audit.pipelineEvents.kind.all") },
            { value: "run", label: t("audit.pipelineEvents.kind.run") },
            { value: "phase", label: t("audit.pipelineEvents.kind.phase") },
            { value: "translation", label: t("audit.pipelineEvents.kind.translation") },
          ]}
        />
        <Button onClick={applyFilters}>{t("audit.pipelineEvents.apply")}</Button>
      </div>
      <div style={{
        borderRadius: "var(--radius-panel)",
        border: "1px solid var(--color-border)",
        backgroundColor: "var(--color-surface)",
        padding: "4px 20px 12px",
        minWidth: 0,
      }}>
        {query.isLoading ? (
          <div style={{ padding: 24, textAlign: "center" }}><Spin /></div>
        ) : events.length === 0 ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t("audit.pipelineEvents.empty")} />
        ) : (
          events.map((event) => <EventRow key={event.event_id} event={event} t={t} />)
        )}
      </div>
    </section>
  );
}
