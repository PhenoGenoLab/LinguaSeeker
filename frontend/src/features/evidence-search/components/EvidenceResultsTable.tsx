import { STATUS_VARIANT } from "@/lib/constants/statusVariant";
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  Layers3,
  Search,
  BarChart3,
  Calendar,
} from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { Badge } from "@/components/ui/Badge";
import type { EvidenceSearchResult } from "../types/evidenceSearch";
import { EvidenceTableSkeleton } from "./EvidenceTableSkeleton";
import {
  buildLiteratureRows,
  type LiteratureEvidenceRow,
} from "../utils/literatureRows";
import {
  joinedLabel,
  literatureTitle,
  formatEvidenceDate,
} from "../utils/literatureDisplay";
import {
  TokenList,
  StatBadge,
  LiteratureCell,
  LiteratureIdentifiers,
  EvidenceFocusCell,
  DiseaseCell,
  ClassificationCell,
  CreatedCell,
  ReviewCell,
  FieldsCell,
} from "./evidenceTableColumns";

interface EvidenceResultsTableProps {
  results: EvidenceSearchResult[];
  total: number;
  page: number;
  pageSize: number;
  isLoading?: boolean;
  onPageChange?: (page: number) => void;
  onRowClick?: (item: LiteratureEvidenceRow) => void;
  onClear?: () => void;
}

export function EvidenceResultsTable({
  results,
  total,
  page,
  pageSize,
  isLoading,
  onPageChange,
  onRowClick,
  onClear,
}: EvidenceResultsTableProps) {
  const rows = buildLiteratureRows(results);
  const { t } = useI18n();
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const startItem = (page - 1) * pageSize + 1;
  const endItem = Math.min(page * pageSize, total);

  if (isLoading) {
    return <EvidenceTableSkeleton />;
  }

  if (rows.length === 0) {
    return (
      <div
        style={{
          borderRadius: "var(--radius-card)",
          border: "1px dashed var(--color-border-strong)",
          backgroundColor: "var(--color-surface)",
          padding: "64px 24px",
          textAlign: "center",
        }}
      >
        <Search
          style={{ width: 28, height: 28, color: "var(--color-text-muted)", margin: "0 auto 12px" }}
          aria-hidden="true"
        />
        <p style={{ margin: 0, fontSize: 14, fontWeight: 500, color: "var(--color-text)" }}>
          {t("evidence.results.empty")}
        </p>
        <p style={{ margin: "4px auto 0", maxWidth: 384, fontSize: 13, lineHeight: "19px", color: "var(--color-text-secondary)" }}>
          {t("evidence.results.guidance")}
        </p>
        {onClear && (
          <button
            type="button"
            className="ls-pill ls-pill-outline"
            style={{ marginTop: 16 }}
            onClick={onClear}
          >
            {t("evidence.search.clear")}
          </button>
        )}
      </div>
    );
  }

  return (
      <div className="content-fade-in" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {/* Results header with stats and pagination */}
        <div
          className="edb-results-header"
          style={{
            borderRadius: "var(--radius-panel)",
            border: "1px solid var(--color-border)",
            backgroundColor: "var(--color-surface)",
            padding: "20px 24px",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
            <div>
              <p style={{ fontSize: 16, lineHeight: "24px", fontWeight: 600, color: "var(--color-text-strong)", margin: 0 }}>
                {rows.length} {t("evidence.results.rows")}
              </p>
              <p style={{ margin: "2px 0 0", fontSize: 12, lineHeight: "16px", color: "var(--color-text-muted)" }}>
                {total} {t("evidence.results.groups")}
                <span style={{ margin: "0 6px" }}>·</span>
                {t("evidence.results.showing", { from: String(startItem), to: String(endItem) })}
              </p>
            </div>
          </div>

          {/* Pagination */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <button
              className="ls-pill ls-pill-outline"
              style={{ width: 36, padding: 0 }}
              onClick={() => onPageChange?.(page - 1)}
              disabled={page <= 1}
              aria-label={t("evidence.results.prevPage")}
            >
              <ChevronLeft style={{ width: 18, height: 18 }} />
            </button>
            <div
              style={{
                display: "flex",
                height: 36,
                minWidth: "4.5rem",
                alignItems: "center",
                justifyContent: "center",
                borderRadius: 999,
                backgroundColor: "var(--color-bg-muted)",
                padding: "0 12px",
              }}
            >
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 13, fontWeight: 500, color: "var(--color-text)" }}>
                {page}
              </span>
              <span style={{ margin: "0 4px", color: "var(--color-text-muted)" }}>/</span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 13, color: "var(--color-text-secondary)" }}>
                {totalPages}
              </span>
            </div>
            <button
              className="ls-pill ls-pill-outline"
              style={{ width: 36, padding: 0 }}
              onClick={() => onPageChange?.(page + 1)}
              disabled={page >= totalPages}
              aria-label={t("evidence.results.nextPage")}
            >
              <ChevronRight style={{ width: 18, height: 18 }} />
            </button>
          </div>
        </div>

        {/* Mobile cards */}
        <div className="edb-mobile-cards" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {rows.map((row, index) => (
            <button
              key={row.documentId}
              type="button"
              onClick={() => onRowClick?.(row)}
              className="edb-card"
              style={{ animationDelay: `${index * 50}ms` }}
            >
              <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
                <span
                  className="edb-card-icon"
                  style={{
                    display: "flex",
                    height: 44,
                    width: 44,
                    flexShrink: 0,
                    alignItems: "center",
                    justifyContent: "center",
                    borderRadius: 12,
                    backgroundColor: "var(--color-bg-muted)",
                    color: "var(--color-text-secondary)",
                    transition: "background-color 150ms ease-out",
                  }}
                >
                  <FileText style={{ width: 20, height: 20 }} />
                </span>
                <div style={{ minWidth: 0, flex: 1 }}>
                  <p
                    className="edb-card-title edb-line-clamp-2"
                    style={{ fontSize: 14, fontWeight: 600, lineHeight: "20px", color: "var(--color-text)", transition: "color 0.15s" }}
                  >
                    {literatureTitle(row, t)}
                  </p>
                  <LiteratureIdentifiers row={row} />
                </div>
                <Badge variant={STATUS_VARIANT[row.reviewStatus as keyof typeof STATUS_VARIANT] ?? "info"}>
                  {row.reviewStatus}
                </Badge>
              </div>
              <div style={{ marginTop: 16, display: "flex", flexDirection: "column", gap: 12 }}>
                <TokenList values={row.genes} tone="primary" />
                <TokenList values={row.variants} tone="success" />
                <p className="edb-line-clamp-2" style={{ fontSize: 14, color: "var(--color-text-strong)" }}>
                  {joinedLabel(row.diseases)}
                </p>
              </div>
              <div
                style={{
                  marginTop: 16,
                  display: "flex",
                  flexWrap: "wrap",
                  gap: 8,
                  borderTop: "1px solid var(--color-bg-muted)",
                  paddingTop: 12,
                }}
              >
                <StatBadge icon={Layers3} value={row.groupCount} label="groups" />
                <StatBadge icon={BarChart3} value={row.fieldCount} label="fields" />
                <StatBadge icon={Calendar} value={formatEvidenceDate(row.createdAt)} label="" />
              </div>
            </button>
          ))}
        </div>

        {/* Desktop table */}
        <div
          className="edb-desktop-table"
          style={{
            overflowX: "auto",
            overflowY: "hidden",
            borderRadius: "var(--radius-card)",
            border: "1px solid var(--color-border)",
            backgroundColor: "var(--color-surface)",
          }}
        >
          <table style={{ width: "100%", minWidth: 1180, tableLayout: "fixed", fontSize: 14, borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--color-border-divider)" }}>
                <th className="edb-th" style={{ width: "34%" }}>
                  {t("evidence.results.colLiterature")}
                </th>
                <th className="edb-th" style={{ width: "18%" }}>
                  {t("evidence.results.colFocus")}
                </th>
                <th className="edb-th" style={{ width: "15%" }}>
                  {t("evidence.results.colDisease")}
                </th>
                <th className="edb-th" style={{ width: "12%" }}>
                  {t("evidence.results.colClass")}
                </th>
                <th className="edb-th" style={{ width: "9%" }}>
                  {t("evidence.results.colCreated")}
                </th>
                <th className="edb-th" style={{ width: "8%" }}>
                  {t("evidence.results.colReview")}
                </th>
                <th className="edb-th" style={{ width: "4%", textAlign: "right" }}>
                  {t("evidence.results.colFields")}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.documentId}
                  role={onRowClick ? "link" : undefined}
                  tabIndex={onRowClick ? 0 : undefined}
                  aria-label={`${t("evidence.results.openLit")} ${row.title ?? row.pmid ?? row.documentId}`}
                  onClick={() => onRowClick?.(row)}
                  onKeyDown={(e) => {
                    if (onRowClick && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      onRowClick(row);
                    }
                  }}
                  className="edb-table-row"
                  style={{ borderBottom: "1px solid var(--color-border)" }}
                >
                  <td style={{ padding: "14px 16px", verticalAlign: "top" }}>
                    <LiteratureCell row={row} />
                  </td>
                  <td style={{ padding: "14px 16px", verticalAlign: "top" }}>
                    <EvidenceFocusCell row={row} />
                  </td>
                  <td style={{ padding: "14px 16px", verticalAlign: "top" }}>
                    <DiseaseCell row={row} />
                  </td>
                  <td style={{ padding: "14px 16px", verticalAlign: "top" }}>
                    <ClassificationCell row={row} />
                  </td>
                  <td style={{ padding: "14px 16px", verticalAlign: "top" }}>
                    <CreatedCell row={row} />
                  </td>
                  <td style={{ padding: "14px 16px", verticalAlign: "top" }}>
                    <ReviewCell row={row} />
                  </td>
                  <td style={{ padding: "14px 16px", textAlign: "right", verticalAlign: "top" }}>
                    <FieldsCell row={row} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
  );
}
