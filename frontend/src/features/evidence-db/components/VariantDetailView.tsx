import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ArrowLeft,
  BookOpen,
  Stethoscope,
  Layers3,
  AlertCircle,
  ChevronRight,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { App } from "antd";
import { useVariantDetail } from "../hooks/useVariantDetail";
import { VariantDetailSkeleton } from "./VariantDetailSkeleton";
import type { LiteratureReference, VariantIndexEntry, ClassificationLevel } from "../types/variantDb";
import type { ReviewStatusValue } from "@/features/evidence-search/types/evidenceSearch";
import { bulkReviewEvidence } from "@/features/evidence-search/services/evidenceCorrection";
import { aggregateEvidenceFields, type AggregatedEvidenceField } from "../utils/fieldAggregation";
import {
  classificationColor,
  classificationLabel,
} from "../utils/pathogenicity";
import {
  categoryLabel,
} from "@/features/evidence-search/utils/categoryStyles";
import { CATEGORY_COLORS } from "@/features/evidence-search/utils/evidenceDocument";
import {
  getEvidenceDbLabels,
  formatConfidencePercent,
  formatCoverageCount,
  formatReviewedCount,
} from "../utils/fieldLabels";
import { useI18n } from "@/lib/i18n";
import { extractErrorMessage } from "@/lib/api/error";

/* ── Style helpers (replace Tailwind-based classificationBadgeClasses / categoryChipStyle) ── */

function badgeInlineStyle(level: ClassificationLevel): React.CSSProperties {
  const color = classificationColor(level);
  return {
    display: "inline-flex",
    alignItems: "center",
    height: 22,
    borderRadius: 999,
    border: `1px solid ${color}40`,
    padding: "0 10px",
    fontSize: 12,
    fontWeight: 500,
    letterSpacing: 0,
    backgroundColor: `${color}18`,
    color: color,
  };
}

function chipInlineStyle(category?: string | null): React.CSSProperties {
  const hex = category && CATEGORY_COLORS[category]
    ? CATEGORY_COLORS[category].hex
    : "#64748B";
  return {
    display: "inline-flex",
    alignItems: "center",
    height: 18,
    borderRadius: 999,
    border: `1px solid ${hex}40`,
    padding: "0 8px",
    fontSize: 12,
    fontWeight: 500,
    letterSpacing: 0,
    fontFamily: "var(--font-mono)",
    backgroundColor: `${hex}14`,
    color: hex,
  };
}

/* ── Embedded responsive styles ──────────────────────────── */

const embeddedCSS = `
.vdv-hero-inner {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
@media (min-width: 1024px) {
  .vdv-hero-inner {
    flex-direction: row;
    align-items: flex-start;
    justify-content: space-between;
  }
}
.vdv-main-grid {
  display: grid;
  gap: 24px;
  grid-template-columns: minmax(0, 1fr);
}
@media (min-width: 1024px) {
  .vdv-main-grid {
    grid-template-columns: minmax(0, 1fr) 340px;
  }
}
.vdv-back-link:hover {
  color: var(--color-text-strong);
}
.vdv-evidence-item:hover {
  border-color: var(--color-border);
}
.vdv-lit-card:hover {
  border-color: var(--color-border-strong);
  box-shadow: var(--shadow-light);
  transform: translateY(-4px);
}
.vdv-lit-card:hover .vdv-lit-title {
  color: var(--color-primary-600);
}
.vdv-lit-card:hover .vdv-lit-chevron {
  color: var(--color-primary-600);
}
`;

/* ── Confidence Ring ────────────────────────────────────── */

function ConfidenceRing({ value, size = 56 }: { value: number; size?: number }) {
  const pct = Math.round(value * 100);
  const ringColor = pct >= 70 ? "#0da740" : pct >= 40 ? "#f59e0b" : "#d92d20";
  return (
    <div
      className="edb-ring"
      style={
        {
          width: size,
          height: size,
          "--ring-value": pct,
          color: ringColor,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          borderRadius: "50%",
        } as React.CSSProperties
      }
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          borderRadius: "50%",
          backgroundColor: "var(--color-surface)",
          width: size - 8,
          height: size - 8,
        }}
      >
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, fontWeight: 600, color: "var(--color-code-text)" }}>
          {pct}%
        </span>
      </div>
    </div>
  );
}

/* ── Evidence Item Card ─────────────────────────────────── */

function statusColor(status: ReviewStatusValue): string {
  if (status === "approved") return "#077a30";
  if (status === "rejected") return "#b42318";
  if (status === "corrected") return "#a15c07";
  return "#64748B";
}

function AggregatedEvidenceCard({
  group,
  selected,
  expanded,
  busy,
  onToggleSelected,
  onToggleExpanded,
  onApproveAll,
  t,
}: {
  group: AggregatedEvidenceField;
  selected: boolean;
  expanded: boolean;
  busy: boolean;
  onToggleSelected: () => void;
  onToggleExpanded: () => void;
  onApproveAll: () => void;
  t: (key: string, params?: Record<string, unknown>) => string;
}) {
  const cat = group.category;
  const catHex = cat ? CATEGORY_COLORS[cat]?.hex ?? "#64748B" : "#64748B";
  const confidence = group.confidence ?? 0;
  const confColor = confidence >= 0.7 ? "#077a30" : confidence >= 0.4 ? "#a15c07" : "#b42318";
  const reviewColor = statusColor(group.reviewStatus);

  return (
    <div
      className="vdv-evidence-item"
      data-field-card
      tabIndex={0}
      role="group"
      aria-label={`${group.fieldName}, ${group.mentionCount} mentions`}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === " " || event.key === "Enter") {
          event.preventDefault();
          onToggleSelected();
        } else if (event.key.toLowerCase() === "a") {
          event.preventDefault();
          onToggleExpanded();
        }
      }}
      style={{
      display: "flex",
      alignItems: "flex-start",
      gap: 10,
      borderRadius: "var(--radius-deco)",
      border: selected ? "1px solid var(--color-primary-600)" : "1px solid var(--color-border)",
      backgroundColor: "var(--color-surface)",
      padding: 12,
      transition: "border-color 150ms ease-out",
      outlineOffset: 2,
    }}>
      <input
        type="checkbox"
        checked={selected}
        onChange={onToggleSelected}
        aria-label={`Select ${group.fieldName}`}
        style={{ marginTop: 6, flexShrink: 0, cursor: "pointer" }}
      />
      <div
        style={{
          marginTop: 2,
          width: 4,
          height: 32,
          flexShrink: 0,
          borderRadius: 9999,
          backgroundColor: catHex,
        }}
      />
      <div style={{ minWidth: 0, flex: 1 }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
          <div style={{ minWidth: 0 }}>
            <p style={{ fontSize: 14, fontWeight: 500, color: "var(--color-text)", lineHeight: 1.375, margin: 0 }}>
              {group.fieldName}
            </p>
            {group.values.length > 0 && (
              <p style={{
                marginTop: 2,
                fontSize: 14,
                color: "var(--color-text-strong)",
                lineHeight: 1.625,
                display: "-webkit-box",
                WebkitLineClamp: 2,
                WebkitBoxOrient: "vertical",
                overflow: "hidden",
                margin: 0,
                paddingTop: 2,
              }}>
                {group.values.slice(0, 3).join(" · ")}
                {group.values.length > 3 ? ` +${group.values.length - 3}` : ""}
              </p>
            )}
          </div>
          <div style={{ display: "flex", flexShrink: 0, alignItems: "center", gap: 6 }}>
            <span style={{
              display: "inline-flex",
              alignItems: "center",
              borderRadius: 999,
              border: `1px solid ${reviewColor}40`,
              padding: "1px 7px",
              fontSize: 11,
              fontWeight: 500,
              color: reviewColor,
              backgroundColor: `${reviewColor}12`,
            }}>
              {t(`evidenceDb.review.${group.reviewStatus}`)}
            </span>
            {cat && (
              <span style={{ ...chipInlineStyle(cat), flexShrink: 0 }}>
                {cat}
              </span>
            )}
          </div>
        </div>
        <div style={{ marginTop: 6, display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, fontSize: 12, color: "var(--color-text-secondary)" }}>
          <span style={{ fontFamily: "var(--font-mono)" }}>{group.fieldId}</span>
          <span>&middot;</span>
          <span>{t("evidenceDb.card.mentions", { count: String(group.mentionCount) })}</span>
          <span>&middot;</span>
          <span style={{ fontWeight: 500, color: confColor }}>
            {formatConfidencePercent(confidence)} {t("evidenceDb.card.confidence")}
          </span>
          {group.pages.length > 0 && (
            <>
              <span>&middot;</span>
              <span>{group.pages.map((page) => `p.${page}`).join(", ")}</span>
            </>
          )}
          <span style={{ flex: 1 }} />
          {group.reviewStatus !== "approved" && (
            <button
              type="button"
              disabled={busy}
              onClick={(event) => {
                event.stopPropagation();
                onApproveAll();
              }}
              style={{
                border: "1px solid var(--color-success-200)",
                borderRadius: 6,
                backgroundColor: "var(--color-highlight-green)",
                padding: "2px 8px",
                cursor: busy ? "wait" : "pointer",
                fontSize: 11,
                color: "var(--color-success-700)",
              }}
            >
              {t("evidenceDb.card.approveAll", { count: String(group.mentionCount) })}
            </button>
          )}
          <button
            type="button"
            aria-expanded={expanded}
            aria-label={t(expanded ? "evidenceDb.card.collapse" : "evidenceDb.card.expand", {
              count: String(group.mentionCount),
            })}
            onClick={(event) => {
              event.stopPropagation();
              onToggleExpanded();
            }}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 3,
              border: "none",
              background: "none",
              padding: 0,
              cursor: "pointer",
              fontSize: 11,
              color: "var(--color-primary-600)",
            }}
          >
            {expanded
              ? t("evidenceDb.card.collapse")
              : t("evidenceDb.card.expand", { count: String(group.mentionCount) })}
            {expanded
              ? <ChevronUp style={{ width: 12, height: 12 }} />
              : <ChevronDown style={{ width: 12, height: 12 }} />}
          </button>
        </div>
        {expanded && (
          <div style={{
            marginTop: 8,
            borderTop: "1px solid var(--color-border)",
            paddingTop: 8,
            display: "flex",
            flexDirection: "column",
            gap: 4,
          }}>
            {group.items.map((item, index) => (
              <div
                key={`${item.canonical_evidence_id}:${index}`}
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  gap: 8,
                  fontSize: 12,
                  color: "var(--color-text-secondary)",
                }}
              >
                <span style={{
                  flexShrink: 0,
                  fontFamily: "var(--font-mono)",
                  color: "var(--color-text-muted)",
                }}>
                  {item.track ?? "—"}
                </span>
                <span style={{ flex: 1, minWidth: 0, color: "var(--color-text-strong)" }}>
                  {item.value || "—"}
                </span>
                {typeof item.page === "number" && (
                  <span style={{ flexShrink: 0 }}>{t("evidenceDb.card.page", { num: String(item.page) })}</span>
                )}
                <span style={{ flexShrink: 0 }}>{t(`evidenceDb.review.${item.review_status}`)}</span>
                <span style={{ flexShrink: 0, fontFamily: "var(--font-mono)" }}>
                  {formatConfidencePercent(item.confidence ?? 0)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* ── Evidence Category Panel ────────────────────────────── */

function EvidenceCategoryPanel({
  groups,
  category,
  selectedKeys,
  expandedKeys,
  busy,
  onToggleSelected,
  onToggleExpanded,
  onApproveAll,
  t,
}: {
  groups: AggregatedEvidenceField[];
  category: string;
  selectedKeys: Set<string>;
  expandedKeys: Set<string>;
  busy: boolean;
  onToggleSelected: (key: string) => void;
  onToggleExpanded: (key: string) => void;
  onApproveAll: (group: AggregatedEvidenceField) => void;
  t: (key: string, params?: Record<string, unknown>) => string;
}) {
  const hex = CATEGORY_COLORS[category]?.hex ?? "#64748B";
  const label = categoryLabel(category);
  const catGroups = groups.filter((group) => group.category === category);

  if (catGroups.length === 0) return null;

  return (
    <div className="edb-card" style={{ borderRadius: "var(--radius-card)", overflow: "hidden" }}>
      {/* Category header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 10,
          padding: "10px 16px",
          borderBottom: "1px solid var(--color-border)",
          backgroundColor: `${hex}10`,
        }}
      >
        <div
          style={{
            width: 10,
            height: 10,
            borderRadius: "50%",
            backgroundColor: hex,
          }}
        />
        <h3 style={{ fontSize: 16, lineHeight: "24px", fontWeight: 600, letterSpacing: "var(--tracking-title)", color: "var(--color-text-strong)", margin: 0 }}>
          <span style={{ fontFamily: "var(--font-mono)" }}>{category}</span>: {label}
        </h3>
        <span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--color-text-muted)" }}>
          {t("evidenceDb.detail.fieldCount", { count: String(catGroups.length) })}
        </span>
      </div>

      {/* Items */}
      <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 8 }}>
        {catGroups.map((group) => (
          <AggregatedEvidenceCard
            key={group.key}
            group={group}
            selected={selectedKeys.has(group.key)}
            expanded={expandedKeys.has(group.key)}
            busy={busy}
            onToggleSelected={() => onToggleSelected(group.key)}
            onToggleExpanded={() => onToggleExpanded(group.key)}
            onApproveAll={() => onApproveAll(group)}
            t={t}
          />
        ))}
      </div>
    </div>
  );
}

/* ── Literature Reference Card ──────────────────────────── */

function BilingualItemRow({
  fieldName,
  original,
  translated,
}: {
  fieldName: string;
  original?: string | null;
  translated?: string | null;
}) {
  return (
    <div style={{ fontSize: 12, lineHeight: 1.5 }}>
      <span style={{ fontWeight: 500, color: "var(--color-text-strong)" }}>{fieldName}</span>
      <div style={{ display: "flex", gap: 8, marginTop: 2 }}>
        {original && (
          <span style={{
            flex: 1,
            color: "var(--color-blue-700)",
            background: "var(--color-blue-50)",
            borderRadius: 4,
            padding: "2px 6px",
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
          }}>
            {original}
          </span>
        )}
        {translated && (
          <span style={{
            flex: 1,
            color: "var(--color-purple-700)",
            background: "var(--color-highlight-purple)",
            borderRadius: 4,
            padding: "2px 6px",
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
          }}>
            {translated}
          </span>
        )}
      </div>
    </div>
  );
}

function LiteratureReferenceCard({
  reference,
  variantSlug,
  t,
}: {
  reference: LiteratureReference;
  variantSlug: string;
  t: (key: string, params?: Record<string, unknown>) => string;
}) {
  const confidence = Math.round(reference.avgConfidence * 100);
  const confColor = confidence >= 70 ? "#077a30" : confidence >= 40 ? "#a15c07" : "#b42318";
  const bilingualEntries = [...reference.bilingualItems.entries()].slice(0, 3);

  return (
    <Link
      to={`/evidence-db/${encodeURIComponent(variantSlug)}/${encodeURIComponent(reference.sourceDocumentId)}`}
      className="vdv-lit-card"
      style={{
        display: "flex",
        alignItems: "flex-start",
        gap: 12,
        borderRadius: "var(--radius-deco)",
        border: "1px solid var(--color-border)",
        backgroundColor: "var(--color-surface)",
        padding: 16,
        transition: "transform 250ms ease-out, box-shadow 250ms ease-out, border-color 150ms ease-out",
        textDecoration: "none",
        color: "inherit",
      }}
    >
      <div style={{
        display: "flex",
        width: 32,
        height: 32,
        flexShrink: 0,
        alignItems: "center",
        justifyContent: "center",
        borderRadius: 8,
        backgroundColor: "var(--color-highlight-amber)",
        color: "var(--color-warning-text)",
      }}>
        <BookOpen style={{ width: 16, height: 16 }} />
      </div>
      <div style={{ minWidth: 0, flex: 1 }}>
        <p className="vdv-lit-title" style={{
          fontSize: 14,
          fontWeight: 500,
          color: "var(--color-text)",
          lineHeight: 1.375,
          display: "-webkit-box",
          WebkitLineClamp: 2,
          WebkitBoxOrient: "vertical",
          overflow: "hidden",
          transition: "color 0.15s",
          margin: 0,
        }}>
          {reference.title}
        </p>
        <div style={{
          marginTop: 4,
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          columnGap: 8,
          rowGap: 2,
          fontSize: 12,
          color: "var(--color-text-secondary)",
        }}>
          {reference.pmid && (
            <span style={{ fontFamily: "var(--font-mono)" }}>PMID:{reference.pmid}</span>
          )}
          {reference.doi && (
            <span style={{ fontFamily: "var(--font-mono)" }}>DOI:{reference.doi.slice(0, 20)}&hellip;</span>
          )}
          <span>{t("evidenceDb.detail.fieldCount", { count: String(reference.fieldCount) })}</span>
          <span style={{ fontWeight: 500, color: confColor }}>
            {confidence}%
          </span>
          <span>
            {formatReviewedCount(reference.reviewProgress, t)}
          </span>
        </div>
        <div style={{ marginTop: 6, display: "flex", flexWrap: "wrap", gap: 4 }}>
          {reference.hasFullText && (
            <span style={chipInlineStyle("F")}>{t("evidenceDb.detail.fullText")}</span>
          )}
          {reference.hasTranslation && (
            <span style={chipInlineStyle("I")}>{t("evidenceDb.detail.translated")}</span>
          )}
          {reference.conflictCount > 0 && (
            <span
              style={{
                borderRadius: 999,
                border: "1px solid var(--color-error-border)",
                backgroundColor: "var(--color-error-bg)",
                padding: "2px 6px",
                fontSize: 12,
                fontWeight: 500,
                color: "var(--color-error-text)",
              }}
            >
              {t("evidenceDb.bilingual.conflictCount", { count: String(reference.conflictCount) })}
            </span>
          )}
          {reference.categories.map((cat) => (
            <span
              key={cat}
              style={chipInlineStyle(cat)}
            >
              {cat}
            </span>
          ))}
        </div>
        {/* Bilingual items preview */}
        {bilingualEntries.length > 0 && (
          <div style={{
            marginTop: 8,
            paddingTop: 8,
            borderTop: "1px solid var(--color-bg-muted)",
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}>
            <div style={{ display: "flex", gap: 8, fontSize: 12, fontWeight: 500, color: "var(--color-text-muted)" }}>
              <span style={{ flex: 1, color: "var(--color-blue-700)" }}>{t("evidenceDb.detail.original")}</span>
              <span style={{ flex: 1, color: "var(--color-purple-700)" }}>{t("evidenceDb.detail.translatedLabel")}</span>
            </div>
            {bilingualEntries.map(([id, pair]) => (
              <BilingualItemRow
                key={id}
                fieldName={pair.original?.field_name ?? pair.translated?.field_name ?? id}
                original={pair.original?.value}
                translated={pair.translated?.value}
              />
            ))}
            {reference.bilingualItems.size > 3 && (
              <span style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
                +{reference.bilingualItems.size - 3} more&hellip;
              </span>
            )}
          </div>
        )}
      </div>
      <ChevronRight className="vdv-lit-chevron" style={{
        width: 16,
        height: 16,
        flexShrink: 0,
        color: "var(--color-text-muted)",
        transition: "color 0.15s",
        marginTop: 4,
      }} />
    </Link>
  );
}

/* ── Main View ──────────────────────────────────────────── */

export function VariantDetailView({
  variantSlug,
}: {
  variantSlug: string;
}) {
  const { t } = useI18n();
  const labels = getEvidenceDbLabels(t);
  const location = useLocation();
  const routeState = location.state as { variantEntry?: VariantIndexEntry } | null;
  const seededEntry =
    routeState?.variantEntry?.variantSlug === variantSlug
      ? routeState.variantEntry
      : undefined;
  const { detail, isLoading, error } = useVariantDetail(variantSlug, seededEntry);
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [bulkReviewSubmitting, setBulkReviewSubmitting] =
    useState<ReviewStatusValue | null>(null);
  const fieldGroups = useMemo(
    () => (detail ? aggregateEvidenceFields(detail.displayItems) : []),
    [detail],
  );
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(new Set());
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [confidenceFilter, setConfidenceFilter] = useState<number>(0);
  const categoryOptions = useMemo(
    () =>
      [...new Set(
        fieldGroups
          .map((group) => group.category)
          .filter((category): category is string => Boolean(category)),
      )].sort(),
    [fieldGroups],
  );
  const visibleGroups = useMemo(
    () =>
      fieldGroups.filter((group) => {
        if (categoryFilter !== "all" && group.category !== categoryFilter) {
          return false;
        }
        if (confidenceFilter > 0 && (group.confidence ?? 0) < confidenceFilter) {
          return false;
        }
        return true;
      }),
    [fieldGroups, categoryFilter, confidenceFilter],
  );

  useEffect(() => {
    setSelectedKeys((current) => {
      const available = new Set(fieldGroups.map((group) => group.key));
      return new Set([...current].filter((key) => available.has(key)));
    });
  }, [fieldGroups]);

  const toggleSelected = (key: string) => {
    setSelectedKeys((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const toggleExpanded = (key: string) => {
    setExpandedKeys((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const toggleAll = () => {
    const allVisibleSelected =
      visibleGroups.length > 0 &&
      visibleGroups.every((group) => selectedKeys.has(group.key));
    setSelectedKeys(
      allVisibleSelected
        ? new Set()
        : new Set(visibleGroups.map((group) => group.key)),
    );
  };

  const runBulkReview = useCallback(async (
    targetGroups: AggregatedEvidenceField[],
    status: ReviewStatusValue,
  ) => {
    const evidenceIds = targetGroups.flatMap((group) => group.itemIds);
    if (!evidenceIds.length) return;
    setBulkReviewSubmitting(status);
    try {
      const result = await bulkReviewEvidence(evidenceIds, status);
      const failed = new Set(result.failed);
      await queryClient.invalidateQueries({ queryKey: ["evidence-db"] });
      setSelectedKeys((current) => {
        const next = new Set<string>();
        for (const key of current) {
          const group = fieldGroups.find((candidate) => candidate.key === key);
          if (group?.itemIds.some((id) => failed.has(id))) next.add(key);
        }
        return next;
      });
      const updated = evidenceIds.length - failed.size;
      if (failed.size) {
        message.warning(t("evidence.bulkReview.partial", {
          updated: String(updated),
          failed: String(failed.size),
        }));
      } else {
        message.success(t("evidence.bulkReview.success", {
          count: String(updated),
          status: t(`evidenceDb.review.${status}`),
        }));
      }
    } catch (bulkError) {
      message.error(extractErrorMessage(bulkError, t("evidence.review.error")));
    } finally {
      setBulkReviewSubmitting(null);
    }
  }, [fieldGroups, message, queryClient, t]);

  const handleBulkReview = useCallback(
    (status: ReviewStatusValue) =>
      runBulkReview(
        fieldGroups.filter((group) => selectedKeys.has(group.key)),
        status,
      ),
    [fieldGroups, runBulkReview, selectedKeys],
  );

  const handleApproveAll = useCallback(
    (group: AggregatedEvidenceField) => void runBulkReview([group], "approved"),
    [runBulkReview],
  );

  const handleFieldKeyDown = useCallback((event: React.KeyboardEvent) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      return;
    }
    const cards = Array.from(
      document.querySelectorAll<HTMLElement>("[data-field-card]"),
    );
    if (!cards.length) return;
    const active = document.activeElement as HTMLElement | null;
    const activeCard = active?.closest<HTMLElement>("[data-field-card]") ?? null;
    const index = activeCard ? cards.indexOf(activeCard) : -1;
    if (index === -1) return;
    event.preventDefault();
    let nextIndex = index;
    if (event.key === "ArrowDown") nextIndex = index + 1;
    else if (event.key === "ArrowUp") nextIndex = index - 1;
    else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = cards.length - 1;
    cards[Math.max(0, Math.min(cards.length - 1, nextIndex))]?.focus();
  }, []);

  if (isLoading) {
    return <VariantDetailSkeleton />;
  }

  if (error || !detail) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <Link
          to="/evidence-db"
          className="vdv-back-link"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            fontSize: 14,
            color: "var(--color-text-secondary)",
            textDecoration: "none",
          }}
        >
          <ArrowLeft style={{ width: 16, height: 16 }} />
          {t("evidenceDb.detail.back")}
        </Link>
        <div style={{
          display: "flex",
          alignItems: "center",
          gap: 12,
          borderRadius: "var(--radius-card)",
          border: "1px solid var(--color-error-border)",
          backgroundColor: "var(--color-error-bg)",
          padding: 16,
          fontSize: 14,
          color: "var(--color-error-text)",
        }}>
          <AlertCircle style={{ width: 20, height: 20, flexShrink: 0 }} />
          <span>{t("evidenceDb.detail.notFound")}</span>
        </div>
      </div>
    );
  }

  const { entry, literature, reconciledItems, quality } = detail;

  return (
    <div className="content-fade-in" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <style>{embeddedCSS}</style>

      {/* Back navigation */}
      <Link
        to="/evidence-db"
        className="vdv-back-link"
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
          fontSize: 13,
          color: "var(--color-text-secondary)",
          textDecoration: "none",
          transition: "color 150ms ease-out",
        }}
      >
        <ArrowLeft style={{ width: 16, height: 16 }} />
        {t("evidenceDb.detail.back")}
      </Link>

      {/* Variant summary */}
      <section
        className="edb-hero"
        style={{
          borderRadius: "var(--radius-card)",
          border: "1px solid var(--color-border)",
          overflow: "hidden",
        }}
      >
        <div style={{ padding: 24 }}>
          <div className="vdv-hero-inner">
            {/* Main info */}
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
                <h1 style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 28,
                  lineHeight: "36px",
                  fontWeight: 600,
                  letterSpacing: "var(--tracking-num)",
                  color: "var(--color-text-strong)",
                  margin: 0,
                }}>
                  {entry.gene}
                </h1>
                <span style={badgeInlineStyle(entry.classificationLevel)}>
                  {classificationLabel(entry.classificationLevel)}
                </span>
              </div>
              <p style={{
                fontFamily: "var(--font-mono)",
                fontSize: 16,
                lineHeight: "24px",
                color: "var(--color-text-secondary)",
                marginBottom: 4,
                margin: 0,
                paddingBottom: 4,
              }}>
                {entry.variant}
              </p>
              {entry.disease && (
                <p style={{ fontSize: 14, color: "var(--color-text-strong)", margin: 0 }}>
                  <Stethoscope style={{ display: "inline", width: 16, height: 16, marginRight: 4, verticalAlign: "-2px", color: "var(--color-text-muted)" }} />
                  {entry.disease}
                </p>
              )}
              {entry.classification && (
                <p style={{ fontSize: 12, color: "var(--color-text-secondary)", marginTop: 4, margin: 0 }}>
                  {entry.classification}
                </p>
              )}
              {quality.conflictCount > 0 && (
                <span
                  style={{
                    marginTop: 10,
                    display: "inline-flex",
                    alignItems: "center",
                    borderRadius: 6,
                    border: "1px solid var(--color-error-border)",
                    backgroundColor: "var(--color-error-bg)",
                    padding: "3px 8px",
                    fontSize: 12,
                    fontWeight: 500,
                    color: "var(--color-error-text)",
                  }}
                >
                  {t("evidenceDb.detail.conflicts")}
                </span>
              )}
            </div>

            {/* Stats */}
            <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <ConfidenceRing value={entry.avgConfidence} size={56} />
              <div style={{
                display: "grid",
                gridTemplateColumns: "repeat(2, 1fr)",
                columnGap: 24,
                rowGap: 4,
              }}>
                <div>
                  <p style={{ fontFamily: "var(--font-mono)", fontSize: 20, lineHeight: "28px", fontWeight: 500, fontVariantNumeric: "tabular-nums", letterSpacing: "var(--tracking-num)", color: "var(--color-text-strong)", margin: 0 }}>
                    {entry.literatureCount}
                  </p>
                  <p style={{ fontSize: 12, color: "var(--color-text-secondary)", margin: 0 }}>{labels.literature}</p>
                </div>
                <div>
                  <p style={{ fontFamily: "var(--font-mono)", fontSize: 20, lineHeight: "28px", fontWeight: 500, fontVariantNumeric: "tabular-nums", letterSpacing: "var(--tracking-num)", color: "var(--color-text-strong)", margin: 0 }}>
                    {fieldGroups.length}
                  </p>
                  <p style={{ fontSize: 12, color: "var(--color-text-secondary)", margin: 0 }}>{labels.evidenceFields}</p>
                </div>
                <div>
                  <p style={{ fontFamily: "var(--font-mono)", fontSize: 20, lineHeight: "28px", fontWeight: 500, fontVariantNumeric: "tabular-nums", letterSpacing: "var(--tracking-num)", color: "var(--color-text-strong)", margin: 0 }}>
                    {formatCoverageCount(quality.coverage)}
                  </p>
                  <p style={{ fontSize: 12, color: "var(--color-text-secondary)", margin: 0 }}>{labels.coverage}</p>
                </div>
                <div>
                  <p style={{ fontFamily: "var(--font-mono)", fontSize: 20, lineHeight: "28px", fontWeight: 500, fontVariantNumeric: "tabular-nums", letterSpacing: "var(--tracking-num)", color: "var(--color-text-strong)", margin: 0 }}>
                    {quality.reviewProgress.reviewed}/{quality.reviewProgress.total}
                  </p>
                  <p style={{ fontSize: 12, color: "var(--color-text-secondary)", margin: 0 }}>{labels.reviewed}</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Two-column layout: Evidence + Literature */}
      <div className="vdv-main-grid">
        {/* Main: Evidence by Category */}
        <div
          onKeyDown={handleFieldKeyDown}
          style={{ display: "flex", flexDirection: "column", gap: 16 }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <h2 style={{
              fontFamily: "var(--font-display)",
              fontSize: 20,
              lineHeight: "30px",
              fontWeight: 600,
              letterSpacing: "var(--tracking-title)",
              color: "var(--color-text-strong)",
              margin: 0,
            }}>
              {t("evidenceDb.detail.evidenceFields")}
            </h2>
            <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
              {reconciledItems.length > 0
                ? t("evidenceDb.detail.reconciled", {
                    fields: String(fieldGroups.length),
                    categories: String(categoryOptions.length),
                  })
                : t("evidenceDb.detail.extracted", {
                    fields: String(fieldGroups.length),
                    categories: String(categoryOptions.length),
                  })}
            </span>
          </div>

          <div style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: 12,
            borderRadius: "var(--radius-deco)",
            border: "1px solid var(--color-border)",
            backgroundColor: "var(--color-surface)",
            padding: "8px 12px",
            fontSize: 12,
            color: "var(--color-text-secondary)",
          }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              {t("evidenceDb.detail.filterCategory")}
              <select
                value={categoryFilter}
                onChange={(event) => setCategoryFilter(event.target.value)}
                style={{
                  border: "1px solid var(--color-border)",
                  borderRadius: 6,
                  backgroundColor: "var(--color-surface)",
                  padding: "2px 6px",
                  fontSize: 12,
                  color: "var(--color-text-strong)",
                }}
              >
                <option value="all">{t("evidenceDb.detail.allCategories")}</option>
                {categoryOptions.map((category) => (
                  <option key={category} value={category}>{category}</option>
                ))}
              </select>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              {t("evidenceDb.detail.filterConfidence")}
              <select
                value={String(confidenceFilter)}
                onChange={(event) => setConfidenceFilter(Number(event.target.value))}
                style={{
                  border: "1px solid var(--color-border)",
                  borderRadius: 6,
                  backgroundColor: "var(--color-surface)",
                  padding: "2px 6px",
                  fontSize: 12,
                  color: "var(--color-text-strong)",
                }}
              >
                <option value="0">{t("evidenceDb.detail.anyConfidence")}</option>
                <option value="0.4">≥ 40%</option>
                <option value="0.7">≥ 70%</option>
              </select>
            </label>
            <span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)" }}>
              {t("evidenceDb.showing", {
                count: String(visibleGroups.length),
                total: String(fieldGroups.length),
              })}
            </span>
          </div>

          <div
            style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: 8,
            borderRadius: "var(--radius-deco)",
            border: "1px solid var(--color-border)",
            backgroundColor: "var(--color-surface)",
            padding: "8px 12px",
          }}>
            <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>
              {selectedKeys.size > 0
                ? t("evidenceDb.bulk.selected", { count: String(selectedKeys.size) })
                : t("evidenceDb.bulk.hint")}
            </span>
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
              {visibleGroups.length > 0 && visibleGroups.every((group) => selectedKeys.has(group.key))
                ? t("evidenceDb.bulk.clear")
                : t("evidenceDb.bulk.selectAll")}
            </button>
            <span style={{ flex: 1 }} />
            {(["approved", "rejected", "provisional"] as ReviewStatusValue[]).map((status) => (
              <button
                key={status}
                type="button"
                disabled={!selectedKeys.size || bulkReviewSubmitting !== null}
                onClick={() => void handleBulkReview(status)}
                style={{
                  border: "1px solid var(--color-border)",
                  borderRadius: 6,
                  backgroundColor: "var(--color-surface)",
                  padding: "3px 8px",
                  cursor: bulkReviewSubmitting !== null ? "wait" : "pointer",
                  fontSize: 12,
                  color: "var(--color-text-strong)",
                  opacity: selectedKeys.size ? 1 : 0.5,
                }}
              >
                {t(`evidence.review.action.${status}`)}
              </button>
            ))}
          </div>

          {visibleGroups.length === 0 ? (
            <div style={{
              borderRadius: "var(--radius-card)",
              border: "1px dashed var(--color-border-strong)",
              padding: "48px 0",
              textAlign: "center",
            }}>
              <Layers3 style={{ width: 32, height: 32, color: "var(--color-text-muted)", margin: "0 auto 8px" }} />
              <p style={{ fontSize: 14, color: "var(--color-text-secondary)", margin: 0 }}>
                {t("evidenceDb.detail.noFields")}
              </p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {categoryOptions.map((cat) => (
                <EvidenceCategoryPanel
                  key={cat}
                  groups={visibleGroups}
                  category={cat}
                  selectedKeys={selectedKeys}
                  expandedKeys={expandedKeys}
                  busy={bulkReviewSubmitting !== null}
                  onToggleSelected={toggleSelected}
                  onToggleExpanded={toggleExpanded}
                  onApproveAll={handleApproveAll}
                  t={t}
                />
              ))}
            </div>
          )}
        </div>

        {/* Sidebar: Literature References */}
        <aside style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <h2 style={{
              fontFamily: "var(--font-display)",
              fontSize: 20,
              lineHeight: "30px",
              fontWeight: 600,
              letterSpacing: "var(--tracking-title)",
              color: "var(--color-text-strong)",
              margin: 0,
            }}>
              {t("evidenceDb.detail.references")}
            </h2>
            <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
              {t("evidenceDb.detail.sources", { count: String(literature.length) })}
            </span>
          </div>

          {literature.length === 0 ? (
            <div style={{
              borderRadius: "var(--radius-card)",
              border: "1px dashed var(--color-border-strong)",
              padding: "48px 0",
              textAlign: "center",
            }}>
              <BookOpen style={{ width: 32, height: 32, color: "var(--color-text-muted)", margin: "0 auto 8px" }} />
              <p style={{ fontSize: 14, color: "var(--color-text-secondary)", margin: 0 }}>{t("evidenceDb.detail.noRefs")}</p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {literature.map((ref) => (
                <LiteratureReferenceCard
                  key={ref.sourceDocumentId}
                  reference={ref}
                  variantSlug={variantSlug}
                  t={t}
                />
              ))}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
