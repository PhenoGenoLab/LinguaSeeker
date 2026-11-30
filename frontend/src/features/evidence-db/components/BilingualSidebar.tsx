import { useEffect, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { EVIDENCE_CATEGORIES } from "@/features/evidence-search/utils/evidenceDocument";
import type { ReviewStatusValue } from "@/features/evidence-search/types/evidenceSearch";
import { CategoryToggle, EvidenceNavigator } from "./SidebarControls";
import { useI18n } from "@/lib/i18n";
import type { AggregatedEvidenceField } from "../utils/fieldAggregation";

const STATUS_TONES: Record<ReviewStatusValue, { bg: string; color: string; border: string }> = {
  provisional: { bg: "var(--color-bg)", color: "var(--color-text-strong)", border: "var(--color-border)" },
  approved: { bg: "var(--color-highlight-green)", color: "var(--color-success-700)", border: "var(--color-success-200)" },
  corrected: { bg: "var(--color-highlight-amber)", color: "var(--color-warning-text)", border: "var(--color-highlight-amber-border)" },
  rejected: { bg: "var(--color-error-bg)", color: "var(--color-error-text)", border: "var(--color-error-border)" },
};

/* ── Bilingual Evidence Sidebar ─────────────────────────── */

export function BilingualSidebar({
  categoryCounts,
  enabledCategories,
  toggleCategory,
  toggleAllCategories,
  statusCounts,
  enabledStatuses,
  toggleStatus,
  toggleAllStatuses,
  groups,
  selectedEvidenceId,
  onSelectEvidence,
  onBulkReview,
  bulkReviewSubmitting = null,
}: {
  categoryCounts: Record<string, number>;
  enabledCategories: Set<string>;
  toggleCategory: (cat: string) => void;
  toggleAllCategories: (on: boolean) => void;
  statusCounts: Record<string, number>;
  enabledStatuses: Set<string>;
  toggleStatus: (status: string) => void;
  toggleAllStatuses: (on: boolean) => void;
  groups: AggregatedEvidenceField[];
  selectedEvidenceId?: string;
  onSelectEvidence: (id: string) => void;
  onBulkReview: (ids: string[], status: ReviewStatusValue) => Promise<void>;
  bulkReviewSubmitting?: ReviewStatusValue | null;
}) {
  const { t } = useI18n();
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());

  useEffect(() => {
    setSelectedKeys((current) => {
      const available = new Set(groups.map((group) => group.key));
      return new Set([...current].filter((key) => available.has(key)));
    });
  }, [groups]);

  const selectedIds = groups
    .filter((group) => selectedKeys.has(group.key))
    .flatMap((group) => group.itemIds);

  const toggleSelected = (key: string) => {
    setSelectedKeys((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const toggleAll = () => {
    setSelectedKeys(
      selectedKeys.size === groups.length
        ? new Set()
        : new Set(groups.map((group) => group.key)),
    );
  };

  const runBulkReview = async (status: ReviewStatusValue) => {
    if (!selectedIds.length) return;
    try {
      await onBulkReview(selectedIds, status);
      setSelectedKeys(new Set());
    } catch {
      // The parent renders the API error; keep the selection for a retry.
    }
  };

  const reviewStatusOptions: Array<{ value: ReviewStatusValue; label: string }> = [
    { value: "provisional", label: t("evidenceDb.sidebar.statusProvisional") },
    { value: "approved", label: t("evidenceDb.sidebar.statusApproved") },
    { value: "corrected", label: t("evidenceDb.sidebar.statusCorrected") },
    { value: "rejected", label: t("evidenceDb.sidebar.statusRejected") },
  ];

  return (
    <aside style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Category toggles */}
      <div className="edb-card" style={{ borderRadius: "var(--radius-card)", padding: 20 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
          <h3 style={{
            fontSize: 14,
            lineHeight: "20px",
            fontWeight: 600,
            color: "var(--color-text-strong)",
            letterSpacing: "var(--tracking-cn)",
            margin: 0,
          }}>
            {t("evidenceDb.sidebar.layers")}
          </h3>
          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              onClick={() => toggleAllCategories(true)}
              className="bev-eye-btn"
              style={{
                cursor: "pointer",
                borderRadius: 4,
                padding: "2px 6px",
                fontSize: 12,
                color: "var(--color-text-muted)",
                border: "none",
                backgroundColor: "transparent",
                display: "flex",
                alignItems: "center",
              }}
              title={t("evidenceDb.sidebar.showAll")}
              aria-label={t("evidenceDb.sidebar.showAll")}
            >
              <Eye style={{ width: 14, height: 14 }} />
            </button>
            <button
              type="button"
              onClick={() => toggleAllCategories(false)}
              className="bev-eye-btn"
              style={{
                cursor: "pointer",
                borderRadius: 4,
                padding: "2px 6px",
                fontSize: 12,
                color: "var(--color-text-muted)",
                border: "none",
                backgroundColor: "transparent",
                display: "flex",
                alignItems: "center",
              }}
              title={t("evidenceDb.sidebar.hideAll")}
              aria-label={t("evidenceDb.sidebar.hideAll")}
            >
              <EyeOff style={{ width: 14, height: 14 }} />
            </button>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {EVIDENCE_CATEGORIES.map((cat) => (
            <CategoryToggle
              key={cat}
              category={cat}
              count={categoryCounts[cat] ?? 0}
              checked={enabledCategories.has(cat)}
              onChange={() => toggleCategory(cat)}
            />
          ))}
        </div>
      </div>

      {/* Review status toggles */}
      <div className="edb-card" style={{ borderRadius: "var(--radius-card)", padding: 20 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
          <h3 style={{
            fontSize: 14,
            lineHeight: "20px",
            fontWeight: 600,
            color: "var(--color-text-strong)",
            letterSpacing: "var(--tracking-cn)",
            margin: 0,
          }}>
            {t("evidenceDb.sidebar.reviewStatus")}
          </h3>
          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              onClick={() => toggleAllStatuses(true)}
              className="bev-eye-btn"
              style={{
                cursor: "pointer",
                borderRadius: 4,
                padding: "2px 6px",
                fontSize: 12,
                color: "var(--color-text-muted)",
                border: "none",
                backgroundColor: "transparent",
                display: "flex",
                alignItems: "center",
              }}
              title={t("evidenceDb.sidebar.showAll")}
              aria-label={t("evidenceDb.sidebar.showAll")}
            >
              <Eye style={{ width: 14, height: 14 }} />
            </button>
            <button
              type="button"
              onClick={() => toggleAllStatuses(false)}
              className="bev-eye-btn"
              style={{
                cursor: "pointer",
                borderRadius: 4,
                padding: "2px 6px",
                fontSize: 12,
                color: "var(--color-text-muted)",
                border: "none",
                backgroundColor: "transparent",
                display: "flex",
                alignItems: "center",
              }}
              title={t("evidenceDb.sidebar.hideAll")}
              aria-label={t("evidenceDb.sidebar.hideAll")}
            >
              <EyeOff style={{ width: 14, height: 14 }} />
            </button>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {reviewStatusOptions.map(({ value, label }) => {
            const checked = enabledStatuses.has(value);
            const tone = STATUS_TONES[value];
            return (
              <label
                key={value}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  borderRadius: 8,
                  border: checked ? `1px solid ${tone.border}` : "1px solid transparent",
                  backgroundColor: checked ? tone.bg : "var(--color-bg)",
                  opacity: checked ? 1 : 0.5,
                  padding: "6px 10px",
                  fontSize: 12,
                  fontWeight: 500,
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggleStatus(value)}
                  style={{
                    position: "absolute",
                    width: 1,
                    height: 1,
                    padding: 0,
                    margin: -1,
                    overflow: "hidden",
                    clip: "rect(0,0,0,0)",
                    whiteSpace: "nowrap",
                    borderWidth: 0,
                  }}
                />
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: "50%",
                    backgroundColor: tone.color,
                  }}
                />
                <span style={{ color: "var(--color-text-strong)" }}>{label}</span>
                <span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", color: "var(--color-text-secondary)" }}>
                  {statusCounts[value] ?? 0}
                </span>
              </label>
            );
          })}
        </div>
      </div>

      {/* Evidence navigator */}
      <div className="edb-card" style={{ borderRadius: "var(--radius-card)", padding: 20 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 8 }}>
          <h3 style={{
            fontSize: 14,
            lineHeight: "20px",
            fontWeight: 600,
            color: "var(--color-text-strong)",
            letterSpacing: "var(--tracking-cn)",
            margin: 0,
          }}>
            {t("evidenceDb.sidebar.evidenceFields")}
          </h3>
          <button
            type="button"
            onClick={toggleAll}
            style={{
              border: "none",
              background: "none",
              padding: 0,
              cursor: "pointer",
              fontSize: 12,
              color: "var(--color-primary-600)",
            }}
          >
            {selectedKeys.size === groups.length
              ? t("evidenceDb.bulk.clear")
              : t("evidenceDb.bulk.selectAll")}
          </button>
        </div>
        {selectedKeys.size > 0 && (
          <div style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: 6,
            borderBottom: "1px solid var(--color-border)",
            paddingBottom: 8,
            marginBottom: 8,
          }}>
            <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>
              {t("evidenceDb.bulk.selected", { count: String(selectedKeys.size) })}
            </span>
            {(["approved", "rejected", "provisional"] as ReviewStatusValue[]).map((status) => (
              <button
                key={status}
                type="button"
                disabled={bulkReviewSubmitting !== null}
                onClick={() => void runBulkReview(status)}
                style={{
                  border: "1px solid var(--color-border)",
                  borderRadius: 6,
                  backgroundColor: "var(--color-surface)",
                  padding: "3px 8px",
                  cursor: bulkReviewSubmitting !== null ? "wait" : "pointer",
                  fontSize: 12,
                  color: "var(--color-text-strong)",
                }}
              >
                {t(`evidence.review.action.${status}`)}
              </button>
            ))}
          </div>
        )}
        <div className="edb-scroll" style={{ maxHeight: 400, overflowY: "auto" }}>
          <EvidenceNavigator
            groups={groups}
            selectedId={selectedEvidenceId}
            onSelect={onSelectEvidence}
            selectedKeys={selectedKeys}
            onToggleSelected={toggleSelected}
          />
        </div>
      </div>
    </aside>
  );
}
