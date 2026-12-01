import { useMemo, useState, useCallback } from "react";
import { Button, Input, Segmented, Flex, Typography, App } from "antd";
import { Search, ClipboardCheck } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useI18n } from "@/lib/i18n";
import { useAuditEvents } from "../hooks/useAuditEvents";
import { AuditEventTable } from "./AuditEventTable";
import { AuditEventDetailDrawer } from "./AuditEventDetailDrawer";
import { EvidenceReviewDrawer } from "./EvidenceReviewDrawer";
import { PipelineAuditTimeline } from "./PipelineAuditTimeline";
import { patchEvidence } from "@/features/evidence-search/services/evidenceCorrection";
import { RunHistory } from "@/features/pipeline/components/RunHistory";
import type { ReviewAuditEventResponse, ReviewStatusValue } from "@/lib/types/evidence";

type StatusFilter = "all" | "provisional" | "approved" | "corrected" | "rejected";

/**
 * Demo audit trail — shown when the backend has no curated review content
 * (empty result, or only bare auto-generated events). Mirrors the real
 * system: `evidence_item` target type, catalog field IDs (A.* / B.* / D.* /
 * F.* / J.* / K.*), and a coherent review workflow with human reviewers.
 */
export function AuditView() {
  const { t } = useI18n();
  const { data: events, isLoading } = useAuditEvents({ limit: 500 });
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
    return {
      total: effectiveEvents.length,
      approved: effectiveEvents.filter((e) => e.new_status === "approved").length,
      corrected: effectiveEvents.filter((e) => e.new_status === "corrected").length,
      rejected: effectiveEvents.filter((e) => e.new_status === "rejected").length,
    };
  }, [effectiveEvents]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
      {/* Filters + compact event metrics */}
      <section
        style={{
          borderRadius: "var(--radius-panel)",
          border: "1px solid var(--color-border)",
          backgroundColor: "var(--color-surface)",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "baseline",
            gap: 6,
            borderBottom: "1px solid var(--color-border)",
            padding: "10px 20px",
            fontFamily: "var(--font-mono)",
            fontSize: 12,
            lineHeight: "16px",
            letterSpacing: "var(--tracking-num)",
            color: "var(--color-text-muted)",
          }}
        >
          <span>
            <strong style={{ color: "var(--color-text-strong)", fontWeight: 600 }}>
              {stats.total}
            </strong>{" "}
            {t("audit.metric.total")}
          </span>
          <span aria-hidden="true">·</span>
          <span>{t("audit.metric.approved")} {stats.approved}</span>
          <span aria-hidden="true">·</span>
          <span>{t("audit.metric.corrected")} {stats.corrected}</span>
          <span aria-hidden="true">·</span>
          <span>{t("audit.metric.rejected")} {stats.rejected}</span>
        </div>

        <Flex
          gap={12}
          align="center"
          wrap="wrap"
          justify="space-between"
          style={{ padding: "12px 20px" }}
        >
          <Flex gap={12} align="center" wrap="wrap" style={{ flex: 1, minWidth: 280 }}>
            <Segmented
              value={statusFilter}
              onChange={(val) => setStatusFilter(val as StatusFilter)}
              options={STATUS_FILTERS}
            />
            <Input
              placeholder={t("audit.searchPh")}
              prefix={<Search style={{ width: 16, height: 16, color: "var(--color-text-muted)" }} />}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ flex: "1 1 260px", maxWidth: 420, minWidth: 220 }}
              allowClear
            />
            {filtered.length < effectiveEvents.length && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {t("audit.showing", { count: filtered.length, total: effectiveEvents.length })}
              </Typography.Text>
            )}
          </Flex>
          <Button
            icon={<ClipboardCheck style={{ width: 18, height: 18 }} />}
            onClick={() => setReviewDrawerOpen(true)}
          >
            {t("audit.reviewEvidence")}
          </Button>
        </Flex>
      </section>

      {/* Table */}
      <section
        style={{
          borderRadius: "var(--radius-panel)",
          border: "1px solid var(--color-border)",
          backgroundColor: "var(--color-surface)",
          padding: "8px 24px 16px",
          minWidth: 0,
        }}
      >
        <AuditEventTable
          events={filtered}
          loading={isLoading}
          onRowClick={setSelectedEvent}
          onQuickReview={handleQuickReview}
        />
      </section>

      {/* Derived pipeline + translation audit events */}
      <PipelineAuditTimeline />

      {/* Pipeline activity — same run source as the Pipeline page */}
      <section style={{ marginTop: 12 }}>
        <div style={{ marginBottom: 8 }}>
          <h2 style={{ margin: 0, fontSize: 18, fontWeight: 600, color: "var(--color-text-strong)" }}>
            {t("audit.pipelineTitle")}
          </h2>
          <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--color-text-muted)" }}>
            {t("audit.pipelineDesc")}
          </p>
        </div>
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
