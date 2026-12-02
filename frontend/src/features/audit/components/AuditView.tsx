import { useMemo, useState, useCallback } from "react";
import { Button, Input, Segmented, App } from "antd";
import { Search, ClipboardCheck } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useI18n } from "@/lib/i18n";
import { WorkspaceState } from "@/components/ui/WorkspaceState";
import { useAuditEvents } from "../hooks/useAuditEvents";
import { AuditEventTable } from "./AuditEventTable";
import { AuditEventDetailDrawer } from "./AuditEventDetailDrawer";
import { EvidenceReviewDrawer } from "./EvidenceReviewDrawer";
import { PipelineAuditTimeline } from "./PipelineAuditTimeline";
import { patchEvidence } from "@/features/evidence-search/services/evidenceCorrection";
import { RunHistory } from "@/features/pipeline/components/RunHistory";
import type { ReviewAuditEventResponse, ReviewStatusValue } from "@/lib/types/evidence";

type StatusFilter = "all" | "provisional" | "approved" | "corrected" | "rejected";

export function AuditView() {
  const { t } = useI18n();
  const { data: events, isLoading, error, refetch, isFetching } = useAuditEvents({ limit: 500 });
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [search, setSearch] = useState("");
  const [selectedEvent, setSelectedEvent] = useState<ReviewAuditEventResponse | null>(null);
  const [reviewDrawerOpen, setReviewDrawerOpen] = useState(false);
  const { message } = App.useApp();
  const queryClient = useQueryClient();

  const effectiveEvents = useMemo(() => events ?? [], [events]);

  const handleQuickReview = useCallback(async (evidenceId: string, status: ReviewStatusValue) => {
    try {
      await patchEvidence(evidenceId, { fields: {}, new_status: status });
      message.success(t("audit.quickReview.success", { status }));
      void queryClient.invalidateQueries({ queryKey: ["audit"] });
    } catch {
      message.error(t("audit.quickReview.error"));
    }
  }, [message, queryClient, t]);

  const STATUS_FILTERS: { value: StatusFilter; label: string }[] = [
    { value: "all", label: t("audit.filter.all") },
    { value: "provisional", label: t("audit.filter.provisional") },
    { value: "approved", label: t("audit.filter.approved") },
    { value: "corrected", label: t("audit.filter.corrected") },
    { value: "rejected", label: t("audit.filter.rejected") },
  ];

  const filtered = useMemo(() => {
    let result = effectiveEvents;

    if (statusFilter !== "all") {
      result = result.filter((e) => e.new_status === statusFilter);
    }

    if (search.trim()) {
      const q = search.toLowerCase();
      result = result.filter(
        (e) =>
          e.canonical_evidence_id.toLowerCase().includes(q) ||
          e.target_type.toLowerCase().includes(q) ||
          (e.change_reason?.toLowerCase().includes(q) ?? false) ||
          e.field_deltas.some((d) => d.field.toLowerCase().includes(q)),
      );
    }

    return result;
  }, [effectiveEvents, statusFilter, search]);

  const stats = useMemo(() => {
    let approved = 0;
    let corrected = 0;
    let rejected = 0;
    for (const event of effectiveEvents) {
      if (event.new_status === "approved") approved += 1;
      else if (event.new_status === "corrected") corrected += 1;
      else if (event.new_status === "rejected") rejected += 1;
    }
    return { total: effectiveEvents.length, approved, corrected, rejected };
  }, [effectiveEvents]);

  return (
    <div className="page-stack">
      <section className="ls-panel ls-panel--flush">
        <div className="ls-toolbar ls-toolbar--ruled" style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
          <span>
            <strong style={{ color: "var(--color-text-strong)", fontWeight: 600 }}>
              {events ? stats.total.toLocaleString() : "—"}
            </strong>{" "}
            {t("audit.metric.total")}
          </span>
          <span>{t("audit.metric.approved")} {events ? stats.approved.toLocaleString() : "—"}</span>
          <span>{t("audit.metric.corrected")} {events ? stats.corrected.toLocaleString() : "—"}</span>
          <span>{t("audit.metric.rejected")} {events ? stats.rejected.toLocaleString() : "—"}</span>
        </div>

        <div className="ls-toolbar">
          <div className="ls-segment-scroll">
            <Segmented
              aria-label={t("audit.filter.label")}
              value={statusFilter}
              onChange={(val) => setStatusFilter(val as StatusFilter)}
              options={STATUS_FILTERS}
            />
          </div>
          <Input
            aria-label={t("audit.searchPh")}
            placeholder={t("audit.searchPh")}
            prefix={<Search size={16} aria-hidden="true" />}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            style={{ flex: "1 1 220px", minWidth: 0 }}
            allowClear
          />
          <Button
            icon={<ClipboardCheck size={18} />}
            onClick={() => setReviewDrawerOpen(true)}
          >
            {t("audit.reviewEvidence")}
          </Button>
          {filtered.length < effectiveEvents.length && (
            <span className="ls-section-sub" style={{ flexBasis: "100%" }} role="status">
              {t("audit.showing", { count: filtered.length, total: effectiveEvents.length })}
            </span>
          )}
        </div>
      </section>

      {isLoading ? (
        <WorkspaceState kind="loading" title={t("audit.loading")} />
      ) : error ? (
        <WorkspaceState
          kind="error"
          title={t("audit.loadError")}
          action={<Button type="primary" loading={isFetching} onClick={() => void refetch()}>{t("workspace.retry")}</Button>}
        />
      ) : filtered.length === 0 && (
        <WorkspaceState kind="empty" title={t("audit.noEvents")} />
      )}
      {filtered.length > 0 && (
        <section className="ls-panel ls-panel--flush">
          <AuditEventTable
            events={filtered}
            onRowClick={setSelectedEvent}
            onQuickReview={handleQuickReview}
          />
        </section>
      )}

      {/* Derived pipeline + translation audit events */}
      <PipelineAuditTimeline />

      {/* Pipeline activity — same run source as the Pipeline page */}
      <section className="page-stack" style={{ marginTop: 12 }}>
        <header>
          <h2 className="ls-section-title">{t("audit.pipelineTitle")}</h2>
          <p className="ls-section-sub">{t("audit.pipelineDesc")}</p>
        </header>
        <RunHistory />
      </section>

      {/* Detail drawer */}
      <AuditEventDetailDrawer
        event={selectedEvent}
        open={selectedEvent !== null}
        onClose={() => setSelectedEvent(null)}
      />

      {/* Evidence review drawer */}
      <EvidenceReviewDrawer
        open={reviewDrawerOpen}
        onClose={() => setReviewDrawerOpen(false)}
      />
    </div>
  );
}
