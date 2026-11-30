import "../evidence-db.css";
import { useMemo, useState, useCallback, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  Dna,
  Search,
  X,
  ChevronLeft,
  ChevronRight,
  AlertCircle,
  ArrowUp,
  ArrowDown,
  Check,
  Columns3,
  Download,
  CircleHelp,
} from "lucide-react";
import { AutoComplete, Checkbox, Dropdown, Input, Select, Tooltip, message } from "antd";
import { CategoryDistributionBar } from "./CategoryDistributionBar";
import { Spinner } from "@/components/ui/Spinner";
import { useVariantIndex } from "../hooks/useVariantIndex";
import { useEvidenceDbViewPrefs } from "../hooks/useEvidenceDbViewPrefs";
import { VariantIndexSkeleton } from "./VariantIndexSkeleton";
import type {
  SortBy,
  SortOrder,
  ReviewStatusFilter,
  SourceLanguageFilter,
  VariantIndexEntry,
  ClassificationLevel,
} from "../types/variantDb";
import type { EvidenceDbViewPrefs } from "../hooks/useEvidenceDbViewPrefs";
import {
  classificationColor,
  classificationLabel,
  classificationShortLabel,
} from "../utils/pathogenicity";
import { CATEGORY_COLORS } from "@/features/evidence-search/utils/evidenceDocument";
import {
  getEvidenceDbLabels,
  formatConfidencePercent,
  formatReviewedCount,
} from "../utils/fieldLabels";
import { useI18n } from "@/lib/i18n";
import {
  formatAppIsoTimestamp,
  formatDate as formatAppDate,
  formatFilenameTimestamp,
} from "@/lib/utils/format";
import { usePagination } from "@/lib/hooks/usePagination";

function formatDate(isoString?: string | null): string {
  return formatAppDate(isoString, "en-US", { month: "short", day: "numeric" });
}

function hasQualityColumn(prefs: EvidenceDbViewPrefs): boolean {
  return prefs.showCategories || prefs.showReviewProgress;
}

function variantGridTemplateColumns(prefs: EvidenceDbViewPrefs, hasSelection: boolean): string {
  const columns: string[] = ["4px"];
  if (hasSelection) columns.push("36px");
  columns.push("2fr", "1.5fr", "100px", "100px", "100px");
  if (hasQualityColumn(prefs)) columns.push("120px");
  if (prefs.showFieldCount) columns.push("70px");
  if (prefs.showSourceLanguage) columns.push("96px");
  if (prefs.showUpdated) columns.push("90px");
  return columns.join(" ");
}

function ColumnHeader({ label, help }: { label: string; help: string }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 4, minWidth: 0 }}>
      <span>{label}</span>
      <Tooltip title={help}>
        <span
          aria-label={help}
          role="img"
          tabIndex={0}
          style={{
            display: "inline-flex",
            alignItems: "center",
            color: "var(--color-text-muted)",
            lineHeight: 1,
          }}
        >
          <CircleHelp size={12} />
        </span>
      </Tooltip>
    </span>
  );
}

/** Color for review status indicators */
function reviewStatusColor(status: string): string {
  switch (status) {
    case "approved": return "#16A34A";
    case "corrected": return "#D97706";
    case "rejected": return "#DC2626";
    default: return "#6B7280";
  }
}

/* ── Sort options ────────────────────────────────────────── */

function getSortOptions(t: (key: string) => string): { value: SortBy; label: string }[] {
  return [
    { value: "gene", label: t("evidenceDb.sort.gene") },
    { value: "variant", label: t("evidenceDb.sort.variant") },
    { value: "disease", label: t("evidenceDb.sort.disease") },
    { value: "evidence", label: t("evidenceDb.sort.evidence") },
    { value: "refs", label: t("evidenceDb.sort.refs") },
    { value: "confidence", label: t("evidenceDb.sort.confidence") },
    { value: "updated", label: t("evidenceDb.sort.updated") },
  ];
}

function getReviewStatusOptions(t: (key: string) => string) {
  return [
    { value: "provisional" as ReviewStatusFilter, label: t("evidenceDb.review.provisional") },
    { value: "approved" as ReviewStatusFilter, label: t("evidenceDb.review.approved") },
    { value: "corrected" as ReviewStatusFilter, label: t("evidenceDb.review.corrected") },
    { value: "rejected" as ReviewStatusFilter, label: t("evidenceDb.review.rejected") },
  ];
}

function getSourceLanguageOptions(t: (key: string) => string) {
  return [
    { value: "en" as SourceLanguageFilter, label: t("evidenceDb.language.en") },
    { value: "zh" as SourceLanguageFilter, label: t("evidenceDb.language.zh") },
    { value: "ja" as SourceLanguageFilter, label: t("evidenceDb.language.ja") },
    { value: "de" as SourceLanguageFilter, label: t("evidenceDb.language.de") },
    { value: "fr" as SourceLanguageFilter, label: t("evidenceDb.language.fr") },
    { value: "ru" as SourceLanguageFilter, label: t("evidenceDb.language.ru") },
  ];
}

function sourceLanguageLabel(code: string | undefined, t: (key: string) => string): string {
  if (!code) return t("evidenceDb.language.unknown");
  const key = `evidenceDb.language.${code}`;
  const label = t(key);
  return label === key ? code.toUpperCase() : label;
}

function sourceLanguageSummary(entry: VariantIndexEntry, t: (key: string) => string): string {
  if (entry.sourceLanguages.length === 0) {
    return "—";
  }
  return entry.sourceLanguages.map((code) => sourceLanguageLabel(code, t)).join(" / ");
}

/* ── Batch export helpers ────────────────────────────────── */

function csvEscape(value: unknown): string {
  const str = value == null ? "" : String(value);
  if (str.includes('"') || str.includes(",") || str.includes("\n") || str.includes("\r")) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function buildExportCsv(entries: VariantIndexEntry[]): string {
  const headers = [
    "gene", "variant", "disease", "classification",
    "evidence_groups", "field_count", "literature_refs", "avg_confidence",
    "review_status", "source_language", "created_at", "title", "doi",
  ];
  const rows = entries.map((e) => [
    e.gene, e.variant, e.disease, e.classification,
    String(e.evidenceGroupCount), String(e.fieldCount), String(e.literatureCount),
    e.avgConfidence.toFixed(2), e.reviewStatus, e.sourceLanguages.join(";"), e.createdAt ?? "",
    e.representative.title ?? "", e.representative.doi ?? "",
  ]);
  return [headers.join(","), ...rows.map((r) => r.map(csvEscape).join(","))].join("\n");
}

function buildExportJson(entries: VariantIndexEntry[]): string {
  const payload = entries.map((e) => ({
    gene: e.gene,
    variant: e.variant,
    disease: e.disease,
    classification: e.classification,
    evidence_groups: e.evidenceGroupCount,
    field_count: e.fieldCount,
    literature_refs: e.literatureCount,
    avg_confidence: Number(e.avgConfidence.toFixed(3)),
    review_status: e.reviewStatus,
    source_language: e.sourceLanguages,
    created_at: e.createdAt ?? null,
    title: e.representative.title ?? null,
    doi: e.representative.doi ?? null,
  }));
  return JSON.stringify({ variants: payload, exported_at: formatAppIsoTimestamp() }, null, 2);
}

function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function exportVariants(
  entries: VariantIndexEntry[],
  format: "csv" | "json",
): void {
  const ts = formatFilenameTimestamp();
  if (format === "csv") {
    triggerDownload(
      new Blob(["\uFEFF" + buildExportCsv(entries)], { type: "text/csv;charset=utf-8" }),
      `evidence-db-${ts}.csv`,
    );
  } else {
    triggerDownload(
      new Blob([buildExportJson(entries)], { type: "application/json;charset=utf-8" }),
      `evidence-db-${ts}.json`,
    );
  }
}


/* ── Main View ──────────────────────────────────────────── */

interface VariantIndexViewProps {
  /** Optional classification level from the hero bar to filter by */
  activeClassification?: ClassificationLevel | null;
  /** Called when the user clears all filters (including hero classification) */
  onClearClassification?: () => void;
}

export function VariantIndexView({ activeClassification, onClearClassification }: VariantIndexViewProps = {}) {
  const { t } = useI18n();
  const labels = getEvidenceDbLabels(t);
  const sortOptions = useMemo(() => getSortOptions(t), [t]);
  const reviewStatusOptions = useMemo(() => getReviewStatusOptions(t), [t]);
  const sourceLanguageOptions = useMemo(() => getSourceLanguageOptions(t), [t]);
  const {
    items,
    total,
    page,
    pageSize,
    stats,
    candidates,
    isLoading,
    isFetching,
    error,
    filters,
    updateFilter,
    setPage,
    clearFilters,
  } = useVariantIndex();
  const { prefs: viewPrefs, setPreference } = useEvidenceDbViewPrefs();

  // Apply hero-level classification filter on top of the hook's own filters
  const effectiveItems = useMemo(
    () => activeClassification
      ? items.filter((e) => e.classificationLevel === activeClassification)
      : items,
    [items, activeClassification],
  );
  const effectiveTotal = activeClassification ? effectiveItems.length : total;

  const totalPages = Math.ceil(effectiveTotal / pageSize);

  const { pageNumbers, canPrev, canNext, goPrev, goNext, goTo } = usePagination({
    page,
    totalPages,
    onPageChange: setPage,
  });

  const [jumpValue, setJumpValue] = useState("");

  const handleJump = useCallback(() => {
    const num = parseInt(jumpValue, 10);
    if (!Number.isNaN(num) && num >= 1 && num <= totalPages) {
      goTo(num);
      setJumpValue("");
    }
  }, [jumpValue, totalPages, goTo]);

  // ── Selection state ──────────────────────────────────────
  const [selectedSlugs, setSelectedSlugs] = useState<Set<string>>(new Set());

  // Reset selection when the visible items change (page / filter / sort)
  const itemSlugsKey = useMemo(() => effectiveItems.map((i) => i.variantSlug).join("\0"), [effectiveItems]);
  useEffect(() => {
    setSelectedSlugs(new Set());
  }, [itemSlugsKey]);

  const toggleSelectOne = useCallback((slug: string) => {
    setSelectedSlugs((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });
  }, []);

  const toggleSelectAll = useCallback(() => {
    setSelectedSlugs((prev) => {
      if (prev.size === effectiveItems.length) return new Set();
      return new Set(effectiveItems.map((i) => i.variantSlug));
    });
  }, [effectiveItems]);

  const selectedEntries = useMemo(
    () => effectiveItems.filter((i) => selectedSlugs.has(i.variantSlug)),
    [effectiveItems, selectedSlugs],
  );

  const handleExport = useCallback(
    (format: "csv" | "json", scope: "selected" | "filtered") => {
      const entries = scope === "selected" ? selectedEntries : effectiveItems;
      if (entries.length === 0) {
        void message.warning(t("evidenceDb.export.empty"));
        return;
      }
      try {
        exportVariants(entries, format);
        void message.success(
          t("evidenceDb.export.success", { count: String(entries.length) }),
        );
      } catch {
        void message.error(t("evidenceDb.export.error"));
      }
    },
    [selectedEntries, effectiveItems, t],
  );

  // ── Sort dropdown handler ────────────────────────────────
  const handleSortChange = useCallback(
    (value: SortBy | "__clear__") => {
      if (value === "__clear__") {
        updateFilter("sortBy", undefined as unknown as SortBy);
        updateFilter("sortOrder", undefined as unknown as SortOrder);
        return;
      }
      // Toggle order if already active; default to asc for textual, desc for numeric
      if (filters.sortBy === value) {
        updateFilter(
          "sortOrder",
          (filters.sortOrder === "asc" ? "desc" : "asc") as SortOrder,
        );
        return;
      }
      const defaultOrder: SortOrder =
        value === "evidence" || value === "refs" || value === "confidence" || value === "updated"
          ? "desc"
          : "asc";
      updateFilter("sortBy", value);
      updateFilter("sortOrder", defaultOrder);
    },
    [filters.sortBy, filters.sortOrder, updateFilter],
  );

  const searchText = filters.gene ?? filters.variant ?? "";
  const hasAnyFilter = !!(
    filters.gene ||
    filters.variant ||
    filters.disease ||
    filters.classification ||
    filters.reviewStatus ||
    filters.sourceLanguage ||
    filters.unmappedOnly ||
    activeClassification
  );
  const allPageSelected = effectiveItems.length > 0 && selectedSlugs.size === effectiveItems.length;
  const anySelected = selectedSlugs.size > 0;

  // Build candidate lists from server-provided distinct values for autocomplete.
  // The backend returns the full pre-filter candidate sets; we filter them
  // client-side by the current search text (the lists are small enough that
  // shipping them whole is cheaper than a per-keystroke round-trip).
  const { geneCandidates, variantCandidates, diseaseCandidates } = useMemo(() => {
    const toOptions = (values: string[], filterText: string) => {
      const q = filterText.toLowerCase();
      return values
        .filter((v) => v.toLowerCase().includes(q))
        .slice(0, 20)
        .map((v) => ({ value: v, label: v }));
    };
    return {
      geneCandidates: toOptions(candidates.genes, searchText),
      variantCandidates: toOptions(candidates.variants, searchText),
      diseaseCandidates: toOptions(candidates.diseases, filters.disease ?? ""),
    };
  }, [candidates, searchText, filters.disease]);

  // Merge gene + variant candidates for the unified search field
  const searchCandidates = useMemo(() => {
    const seen = new Set<string>();
    const merged: { value: string; label: string }[] = [];
    for (const opt of [...geneCandidates, ...variantCandidates]) {
      if (!seen.has(opt.value)) {
        seen.add(opt.value);
        merged.push(opt);
      }
    }
    return merged;
  }, [geneCandidates, variantCandidates]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>

      {/* Search & filter — a single compact toolbar, not a dashboard block */}
      <section
        aria-label={t("evidenceDb.filters.title")}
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
            alignItems: "center",
            justifyContent: "space-between",
            gap: 16,
            padding: "10px 20px",
            borderBottom: "1px solid var(--color-border)",
          }}
        >
          <p
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "baseline",
              gap: 6,
              margin: 0,
              fontFamily: "var(--font-mono)",
              fontSize: 12,
              lineHeight: "16px",
              letterSpacing: "var(--tracking-num)",
              color: "var(--color-text-muted)",
            }}
          >
            <span>
              <strong style={{ color: "var(--color-text-strong)", fontWeight: 600 }}>
                {(stats?.totalVariants ?? 0).toLocaleString()}
              </strong>{" "}
              {t("evidenceDb.summary.variants")}
            </span>
            <span aria-hidden="true">·</span>
            <span>
              {(stats?.totalEvidenceGroups ?? 0).toLocaleString()}{" "}
              {t("evidenceDb.summary.groups")}
            </span>
            <span aria-hidden="true">·</span>
            <span>
              {(stats?.totalLiterature ?? 0).toLocaleString()}{" "}
              {t("evidenceDb.summary.sources")}
            </span>
            <span aria-hidden="true">·</span>
            <span>
              {t("evidenceDb.summary.avg")}{" "}
              {formatConfidencePercent(stats?.avgConfidence ?? 0)}
            </span>
          </p>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <button
              type="button"
              onClick={() => updateFilter("unmappedOnly", !filters.unmappedOnly || undefined)}
              className="ls-pill ls-pill-outline"
              style={{ height: 30, padding: "0 12px", fontSize: 12 }}
            >
              {filters.unmappedOnly
                ? t("evidenceDb.filter.mapped")
                : `${t("evidenceDb.filter.unmapped")} (${(stats?.unmappedVariants ?? 0).toLocaleString()})`}
            </button>
            {hasAnyFilter && (
              <button
                type="button"
                onClick={() => { clearFilters(); onClearClassification?.(); }}
                className="ls-pill ls-pill-outline viv-clear-btn"
                style={{ height: 30, padding: "0 12px", fontSize: 12 }}
              >
                {t("evidenceDb.clearAll")}
              </button>
            )}
          </div>
        </div>

        <div className="viv-filter-grid">
          <AutoComplete
            style={{ width: "100%" }}
            options={searchCandidates}
            value={searchText}
            onChange={(val) => {
              updateFilter("gene", val || undefined);
              if (val) updateFilter("variant", undefined);
            }}
            popupMatchSelectWidth={true}
          >
            <Input
              size="middle"
              placeholder={t("evidenceDb.searchGenePh")}
              prefix={<Search style={{ width: 16, height: 16, color: "var(--color-text-muted)" }} />}
              suffix={
                searchText ? (
                  <button
                    type="button"
                    onClick={() => {
                      updateFilter("gene", undefined);
                      updateFilter("variant", undefined);
                    }}
                    style={{
                      display: "flex",
                      width: 24,
                      height: 24,
                      alignItems: "center",
                      justifyContent: "center",
                      marginRight: -4,
                      cursor: "pointer",
                      border: "none",
                      background: "none",
                      padding: 0,
                      color: "var(--color-text-muted)",
                    }}
                    aria-label={t("evidenceDb.clearSearch")}
                  >
                    <X style={{ width: 14, height: 14 }} />
                  </button>
                ) : undefined
              }
              allowClear={false}
            />
          </AutoComplete>

          <AutoComplete
            style={{ width: "100%" }}
            options={diseaseCandidates}
            value={filters.disease ?? ""}
            onChange={(val) => updateFilter("disease", val || undefined)}
            popupMatchSelectWidth={true}
          >
            <Input
              size="middle"
              placeholder={t("evidenceDb.filterDiseasePh")}
            />
          </AutoComplete>

          <Select
            size="middle"
            allowClear
            aria-label={t("evidenceDb.language.label")}
            placeholder={t("evidenceDb.language.label")}
            value={filters.sourceLanguage}
            onChange={(v) => updateFilter("sourceLanguage", v as SourceLanguageFilter | undefined)}
            style={{ width: "100%" }}
            popupMatchSelectWidth={false}
            options={sourceLanguageOptions}
          />

          <Select
            size="middle"
            allowClear
            aria-label={t("evidenceDb.review.label")}
            placeholder={t("evidenceDb.review.label")}
            value={filters.reviewStatus}
            onChange={(v) => updateFilter("reviewStatus", v as ReviewStatusFilter | undefined)}
            style={{ width: "100%" }}
            popupMatchSelectWidth={false}
            options={reviewStatusOptions}
          />

          <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
            <span
              style={{
                flexShrink: 0,
                fontSize: 12,
                lineHeight: "16px",
                color: "var(--color-text-muted)",
              }}
            >
              {t("evidenceDb.sort.label")}
            </span>
            <Select
              size="middle"
              value={filters.sortBy ?? "__clear__"}
              onChange={(v) => handleSortChange(v as SortBy | "__clear__")}
              style={{ flex: 1, minWidth: 0 }}
              popupMatchSelectWidth={false}
              options={[
                { value: "__clear__", label: t("evidenceDb.sort.default") },
                ...sortOptions,
              ]}
            />
            {filters.sortBy && (
              <button
                type="button"
                onClick={() =>
                  updateFilter(
                    "sortOrder",
                    (filters.sortOrder === "asc" ? "desc" : "asc") as SortOrder,
                  )
                }
                title={
                  filters.sortOrder === "asc"
                    ? t("evidenceDb.sort.orderAsc")
                    : t("evidenceDb.sort.orderDesc")
                }
                className="ls-pill ls-pill-ghost"
                style={{ height: 28, padding: "0 8px", fontSize: 12, flexShrink: 0 }}
              >
                {filters.sortOrder === "asc" ? (
                  <ArrowUp style={{ width: 14, height: 14 }} />
                ) : (
                  <ArrowDown style={{ width: 14, height: 14 }} />
                )}
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Results */}
      {error && effectiveItems.length === 0 ? (
        <div
          role="alert"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 16,
            borderRadius: "var(--radius-card)",
            border: "1px solid var(--color-error-border)",
            backgroundColor: "var(--color-error-bg)",
            padding: "20px 24px",
            fontSize: 14,
            lineHeight: "20px",
            color: "var(--color-error-text)",
          }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
            <AlertCircle style={{ width: 18, height: 18, flexShrink: 0 }} />
            {t("evidenceDb.loadError")}
          </span>
          {hasAnyFilter && (
            <button
              type="button"
              className="ls-pill ls-pill-outline"
              onClick={() => { clearFilters(); onClearClassification?.(); }}
            >
              {t("evidenceDb.clearAll")}
            </button>
          )}
        </div>
      ) : isLoading ? (
        <VariantIndexSkeleton />
      ) : effectiveItems.length === 0 ? (
        <div style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          borderRadius: "var(--radius-card)",
          border: "1px dashed var(--color-border-strong)",
          backgroundColor: "var(--color-surface)",
          padding: "72px 24px",
          textAlign: "center",
        }}>
          <Dna style={{ width: 32, height: 32, color: "var(--color-text-muted)", marginBottom: 12 }} />
          <p style={{ fontSize: 14, fontWeight: 500, color: "var(--color-text-strong)", margin: 0 }}>
            {t("evidenceDb.empty.noVariants")}
          </p>
          <p style={{ fontSize: 13, lineHeight: "19px", color: "var(--color-text-muted)", marginTop: 4, margin: 0 }}>
            {t("evidenceDb.empty.adjustFilters")}
          </p>
          {hasAnyFilter && (
            <button
              type="button"
              className="ls-pill ls-pill-outline"
              style={{ marginTop: 16 }}
              onClick={() => { clearFilters(); onClearClassification?.(); }}
            >
              {t("evidenceDb.clearAll")}
            </button>
          )}
        </div>
      ) : (
        <div className="content-fade-in">
          {/* Result count + column visibility */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "0 4px 8px",
            }}
          >
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                fontFamily: "var(--font-mono)",
                fontSize: 12,
                color: "var(--color-text-muted)",
              }}
            >
              <strong style={{ color: "var(--color-text-strong)", fontWeight: 600 }}>
                {effectiveTotal.toLocaleString()}
              </strong>
              {t("evidenceDb.variantsFound")}
              {isFetching && <Spinner size="sm" />}
            </span>

            <Dropdown
              trigger={["click"]}
              menu={{
                items: [
                  {
                    key: "showFieldCount",
                    label: labels.fieldCount,
                    icon: viewPrefs.showFieldCount ? <Check size={14} /> : <span style={{ width: 14 }} />,
                  },
                  {
                    key: "showSourceLanguage",
                    label: t("evidenceDb.language.label"),
                    icon: viewPrefs.showSourceLanguage ? <Check size={14} /> : <span style={{ width: 14 }} />,
                  },
                  {
                    key: "showCategories",
                    label: labels.categories,
                    icon: viewPrefs.showCategories ? <Check size={14} /> : <span style={{ width: 14 }} />,
                  },
                  {
                    key: "showReviewProgress",
                    label: labels.reviewProgress,
                    icon: viewPrefs.showReviewProgress ? <Check size={14} /> : <span style={{ width: 14 }} />,
                  },
                  {
                    key: "showUpdated",
                    label: labels.updated,
                    icon: viewPrefs.showUpdated ? <Check size={14} /> : <span style={{ width: 14 }} />,
                  },
                ],
                onClick: ({ key }) => {
                  const option = key as
                    | "showFieldCount"
                    | "showSourceLanguage"
                    | "showCategories"
                    | "showReviewProgress"
                    | "showUpdated";
                  setPreference(option, !viewPrefs[option]);
                },
              }}
            >
              <button
                type="button"
                className="ls-pill ls-pill-ghost"
                style={{
                  marginLeft: "auto",
                  height: 28,
                  padding: "0 8px",
                  fontSize: 12,
                  color: "var(--color-text-secondary)",
                }}
              >
                <Columns3 size={14} />
                {t("evidenceDb.columns")}
              </button>
            </Dropdown>
          </div>

          {/* Batch actions bar */}
          {anySelected && (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
                flexWrap: "wrap",
                marginBottom: 12,
                padding: "8px 12px",
                borderRadius: 12,
                border: "1px solid var(--color-border-strong)",
                backgroundColor: "var(--color-bg-muted)",
              }}
            >
              <span
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 12,
                  fontWeight: 500,
                  color: "var(--color-text-strong)",
                }}
              >
                {t("evidenceDb.export.selected", { count: String(selectedSlugs.size) })}
              </span>
              <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <button
                  type="button"
                  className="ls-pill ls-pill-outline"
                  style={{ height: 30, padding: "0 12px", fontSize: 12 }}
                  onClick={() => handleExport("csv", "selected")}
                >
                  <Download size={14} />
                  {t("evidenceDb.export.csv")}
                </button>
                <button
                  type="button"
                  className="ls-pill ls-pill-outline"
                  style={{ height: 30, padding: "0 12px", fontSize: 12 }}
                  onClick={() => handleExport("json", "selected")}
                >
                  <Download size={14} />
                  {t("evidenceDb.export.json")}
                </button>
                <button
                  type="button"
                  className="ls-pill ls-pill-ghost"
                  style={{ height: 30, padding: "0 10px", fontSize: 12 }}
                  onClick={() => setSelectedSlugs(new Set())}
                >
                  {t("evidenceDb.export.clearSelection")}
                </button>
              </div>
            </div>
          )}

          {!anySelected && effectiveItems.length > 0 && (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "flex-end",
                gap: 4,
                marginBottom: 8,
                flexWrap: "wrap",
              }}
            >
              <span style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
                {t("evidenceDb.export.downloadPage")}
              </span>
              <button
                type="button"
                className="ls-pill ls-pill-ghost"
                style={{ height: 30, padding: "0 10px", fontSize: 12 }}
                onClick={() => handleExport("csv", "filtered")}
                disabled={effectiveItems.length === 0}
              >
                <Download size={14} />
                {t("evidenceDb.export.csv")}
              </button>
              <button
                type="button"
                className="ls-pill ls-pill-ghost"
                style={{ height: 30, padding: "0 10px", fontSize: 12 }}
                onClick={() => handleExport("json", "filtered")}
                disabled={effectiveItems.length === 0}
              >
                <Download size={14} />
                {t("evidenceDb.export.json")}
              </button>
            </div>
          )}

          {/* Variant list */}
          <div className="viv-variant-list" style={{ marginTop: 8 }}>
            <div
              className="viv-list-header"
              style={{ gridTemplateColumns: variantGridTemplateColumns(viewPrefs, true) }}
            >
              <span aria-hidden />
              <div style={{ display: "flex", alignItems: "center" }}>
                <Checkbox
                  checked={allPageSelected}
                  indeterminate={anySelected && !allPageSelected}
                  onChange={toggleSelectAll}
                  aria-label={t("evidenceDb.export.selectAll")}
                />
              </div>
              <ColumnHeader
                label={`${t("evidenceDb.listGene")} / ${t("evidenceDb.listVariant")}`}
                help={t("evidenceDb.columnHelp.geneVariant")}
              />
              <ColumnHeader
                label={t("evidenceDb.listDisease")}
                help={t("evidenceDb.columnHelp.disease")}
              />
              <ColumnHeader
                label={t("evidenceDb.listEvidence")}
                help={t("evidenceDb.columnHelp.evidence")}
              />
              <ColumnHeader
                label={t("evidenceDb.listRefs")}
                help={t("evidenceDb.columnHelp.refs")}
              />
              <ColumnHeader
                label={t("evidenceDb.listConf")}
                help={t("evidenceDb.columnHelp.confidence")}
              />
              {hasQualityColumn(viewPrefs) && (
                <span>
                  {viewPrefs.showCategories ? labels.categories : labels.reviewed}
                </span>
              )}
              {viewPrefs.showFieldCount && (
                <ColumnHeader
                  label={t("evidenceDb.listFields")}
                  help={t("evidenceDb.columnHelp.fields")}
                />
              )}
              {viewPrefs.showSourceLanguage && (
                <ColumnHeader
                  label={t("evidenceDb.language.label")}
                  help={t("evidenceDb.columnHelp.sourceLanguage")}
                />
              )}
              {viewPrefs.showUpdated && (
                <ColumnHeader
                  label={labels.updated}
                  help={t("evidenceDb.columnHelp.updated")}
                />
              )}
            </div>
            {effectiveItems.map((entry) => {
              const isSelected = selectedSlugs.has(entry.variantSlug);
              return (
                <div key={entry.variantSlug}>
                  <Link
                    to={`/evidence-db/${encodeURIComponent(entry.variantSlug)}`}
                    state={{ variantEntry: entry }}
                    className="viv-row"
                    style={{
                      gridTemplateColumns: variantGridTemplateColumns(viewPrefs, true),
                      backgroundColor: isSelected ? "var(--color-blue-50)" : undefined,
                    }}
                  >
                    {/* Classification color indicator */}
                    <div
                      style={{
                        width: 4,
                        alignSelf: "stretch",
                        borderRadius: 2,
                        backgroundColor: classificationColor(entry.classificationLevel),
                      }}
                      title={entry.classification || classificationShortLabel(entry.classificationLevel)}
                    />
                    {/* Selection checkbox */}
                    <div
                      style={{ display: "flex", alignItems: "center", justifyContent: "flex-start" }}
                      onClick={(e) => e.stopPropagation()}
                      onKeyDown={(e) => e.stopPropagation()}
                    >
                      <Checkbox
                        checked={isSelected}
                        onChange={() => toggleSelectOne(entry.variantSlug)}
                        aria-label={t("evidenceDb.export.selectRow", {
                          variant: `${entry.gene || "?"} ${entry.variant || "?"}`.trim(),
                        })}
                      />
                    </div>
                    {/* Gene + Variant (primary column) with classification badge */}
                    <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <span className="viv-row-gene">{entry.gene || t("evidenceDb.unknownGene")}</span>
                        {entry.classification && entry.classificationLevel !== "uncertain" && (
                          <span
                            style={{
                              display: "inline-flex",
                              alignItems: "center",
                              height: 20,
                              padding: "0 6px",
                              borderRadius: 6,
                              fontSize: 12,
                              fontWeight: 500,
                              letterSpacing: 0,
                              backgroundColor: `${classificationColor(entry.classificationLevel)}18`,
                              color: classificationColor(entry.classificationLevel),
                              border: `1px solid ${classificationColor(entry.classificationLevel)}30`,
                              flexShrink: 0,
                              lineHeight: 1,
                            }}
                            title={classificationLabel(entry.classificationLevel, t)}
                          >
                            {classificationShortLabel(entry.classificationLevel)}
                          </span>
                        )}
                      </div>
                      <span className="viv-row-variant">{entry.variant || t("evidenceDb.unknownVariant")}</span>
                    </div>
                  {/* Disease with review status */}
                  <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                    <div className="viv-row-disease" title={entry.disease || undefined}>
                      {entry.disease || "—"}
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                      <span
                        style={{
                          width: 6,
                          height: 6,
                          borderRadius: "50%",
                          backgroundColor: reviewStatusColor(entry.reviewStatus),
                          flexShrink: 0,
                        }}
                      />
                      <span style={{ fontSize: 12, lineHeight: "16px", color: "var(--color-text-muted)" }}>
                        {t(`evidenceDb.review.${entry.reviewStatus}`)}
                      </span>
                    </div>
                  </div>

                  {/* Evidence categories as quiet text tokens, not colored chips */}
                  <div className="viv-cell-desktop" style={{ minWidth: 0 }}>
                    {(() => {
                      const cats = Object.entries(entry.categoryDistribution)
                        .filter(([, c]) => c > 0)
                        .sort(([a], [b]) => a.localeCompare(b));
                      if (cats.length === 0) {
                        return <span style={{ color: "var(--color-text-muted)", fontSize: 12 }}>—</span>;
                      }
                      const max = 4;
                      return (
                        <div className="viv-row-cats">
                          {cats.slice(0, max).map(([cat, count]) => {
                            const color = CATEGORY_COLORS[cat]?.hex ?? "var(--color-text-muted)";
                            return (
                              <span
                                key={cat}
                                className="viv-cat-token"
                                style={{ color }}
                                title={`${CATEGORY_COLORS[cat]?.label ?? `Cat. ${cat}`}: ${count}`}
                              >
                                {cat}
                                <span style={{ color: "var(--color-text-muted)", fontWeight: 400 }}>
                                  {count}
                                </span>
                              </span>
                            );
                          })}
                          {cats.length > max && (
                            <span style={{ color: "var(--color-text-muted)" }}>
                              +{cats.length - max}
                            </span>
                          )}
                        </div>
                      );
                    })()}
                  </div>

                  {/* Literature */}
                  <div className="viv-cell-desktop" style={{ minWidth: 0 }}>
                    <span className="viv-row-stat">
                      <span className="viv-row-stat-val">{entry.literatureCount}</span>
                      <span>{t("evidenceDb.statRefs")}</span>
                    </span>
                  </div>

                  {/* Confidence */}
                  <div className="viv-cell-desktop" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <div className="viv-row-stat">
                      <span className="viv-row-stat-val">{formatConfidencePercent(entry.avgConfidence)}</span>
                    </div>
                    <div style={{ width: "100%", height: 3, borderRadius: 2, backgroundColor: "var(--color-border)" }}>
                      <div
                        style={{
                          width: `${Math.round((entry.avgConfidence ?? 0) * 100)}%`,
                          height: 3,
                          borderRadius: 2,
                          backgroundColor: (entry.avgConfidence ?? 0) >= 0.7
                            ? "var(--color-success-600)"
                            : (entry.avgConfidence ?? 0) >= 0.4
                              ? "var(--color-warning-text)"
                              : "var(--color-error-500)",
                        }}
                      />
                    </div>
                  </div>

                  {hasQualityColumn(viewPrefs) && (
                    <div className="viv-cell-desktop" style={{ minWidth: 0 }}>
                      {viewPrefs.showCategories && (
                        <CategoryDistributionBar distribution={entry.categoryDistribution} />
                      )}
                      {viewPrefs.showReviewProgress && (
                        <span style={{ marginTop: viewPrefs.showCategories ? 4 : 0, display: "block", fontSize: 12, color: "var(--color-text-muted)" }}>
                          {formatReviewedCount(entry.reviewProgress)}
                        </span>
                      )}
                    </div>
                  )}

                  {/* Field count */}
                  {viewPrefs.showFieldCount && (
                    <div className="viv-cell-desktop viv-row-stat">
                      <span className="viv-row-stat-val">{entry.fieldCount}</span>
                    </div>
                  )}

                  {/* Source language */}
                  {viewPrefs.showSourceLanguage && (
                    <div className="viv-cell-desktop" style={{ minWidth: 0 }}>
                      <span className="viv-row-lang" title={t("evidenceDb.language.label")}>
                        {sourceLanguageSummary(entry, t)}
                      </span>
                    </div>
                  )}

                  {/* Updated date */}
                  {viewPrefs.showUpdated && (
                    <div className="viv-cell-desktop viv-row-stat viv-row-date" title={entry.createdAt || undefined}>
                      <span>{formatDate(entry.createdAt)}</span>
                    </div>
                  )}

                  {/* Mobile compact stats */}
                  <div className="viv-row-mobile-stats">
                    <span>
                      <span className="viv-row-stat-val">{entry.evidenceGroupCount}</span>{" "}
                      {t("evidenceDb.summary.groups")}
                    </span>
                    <span>
                      <span className="viv-row-stat-val">{entry.literatureCount}</span>{" "}
                      {t("evidenceDb.statRefs")}
                    </span>
                    <span>
                      <span className="viv-row-stat-val">{formatConfidencePercent(entry.avgConfidence)}</span>
                    </span>
                    {entry.classification && entry.classificationLevel !== "uncertain" && (
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          fontSize: 12,
                          fontWeight: 500,
                          color: classificationColor(entry.classificationLevel),
                        }}
                      >
                        {classificationShortLabel(entry.classificationLevel)}
                      </span>
                    )}
                    {viewPrefs.showUpdated && (
                      <span style={{ color: "var(--color-text-muted)", fontSize: 12 }}>
                        {formatDate(entry.createdAt)}
                      </span>
                    )}
                    {viewPrefs.showReviewProgress && (
                      <span style={{ color: "var(--color-text-secondary)", fontSize: 12 }}>
                        {formatReviewedCount(entry.reviewProgress)}
                      </span>
                    )}
                    {viewPrefs.showSourceLanguage && (
                      <span className="viv-source-language-chip">
                        {sourceLanguageSummary(entry, t)}
                      </span>
                    )}
                  </div>
                </Link>
              </div>
              );
            })}
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 6,
              paddingTop: 8,
              flexWrap: "wrap",
            }}>
              <button
                type="button"
                onClick={goPrev}
                disabled={!canPrev}
                className={canPrev ? "viv-page-btn" : undefined}
                style={{
                  display: "flex",
                  width: 36,
                  height: 36,
                  flexShrink: 0,
                  alignItems: "center",
                  justifyContent: "center",
                  borderRadius: 999,
                  border: !canPrev ? "1px solid var(--color-border)" : "1px solid var(--color-border-strong)",
                  fontSize: 14,
                  color: !canPrev ? "var(--color-text-muted)" : "var(--color-text-strong)",
                  cursor: !canPrev ? "not-allowed" : "pointer",
                  backgroundColor: "var(--color-surface)",
                  transition: "background-color 150ms ease-out",
                }}
              >
                <ChevronLeft style={{ width: 16, height: 16 }} />
              </button>
              {pageNumbers.map((p, idx) => {
                if (p < 0) {
                  // Ellipsis placeholder
                  return (
                    <span key={`ellipsis-${idx}`} style={{ padding: "0 2px", color: "var(--color-text-muted)", fontSize: 14 }}>
                      &hellip;
                    </span>
                  );
                }
                const isActive = p === page;
                return (
                  <button
                    key={p}
                    type="button"
                    onClick={() => goTo(p)}
                    className={!isActive ? "viv-page-btn" : undefined}
                    style={{
                      display: "flex",
                      width: 36,
                      height: 36,
                      flexShrink: 0,
                      alignItems: "center",
                      justifyContent: "center",
                      borderRadius: 999,
                      border: isActive ? "1px solid var(--color-solid)" : "1px solid var(--color-border-strong)",
                      fontSize: 14,
                      fontWeight: 500,
                      backgroundColor: isActive ? "var(--color-solid)" : "var(--color-surface)",
                      color: isActive ? "var(--color-solid-text)" : "var(--color-text-strong)",
                      cursor: "pointer",
                      transition: "background-color 150ms ease-out",
                    }}
                  >
                    {p}
                  </button>
                );
              })}
              <input
                className="viv-page-jump-input"
                type="text"
                inputMode="numeric"
                placeholder="#"
                value={jumpValue}
                onChange={(e) => {
                  const v = e.target.value.replace(/\D/g, "");
                  setJumpValue(v);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleJump();
                }}
                onBlur={handleJump}
                aria-label={t("evidenceDb.jumpToPage")}
                title={`${t("evidenceDb.jumpToPage")} (1\u2013${totalPages})`}
              />
              <button
                type="button"
                onClick={goNext}
                disabled={!canNext}
                className={canNext ? "viv-page-btn" : undefined}
                style={{
                  display: "flex",
                  width: 36,
                  height: 36,
                  flexShrink: 0,
                  alignItems: "center",
                  justifyContent: "center",
                  borderRadius: 999,
                  border: !canNext ? "1px solid var(--color-border)" : "1px solid var(--color-border-strong)",
                  fontSize: 14,
                  color: !canNext ? "var(--color-text-muted)" : "var(--color-text-strong)",
                  cursor: !canNext ? "not-allowed" : "pointer",
                  backgroundColor: "var(--color-surface)",
                  transition: "background-color 150ms ease-out",
                }}
              >
                <ChevronRight style={{ width: 16, height: 16 }} />
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
