import { useMemo } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Typography } from "antd";
import { ErrorBoundary } from "@/components/ui/ErrorBoundary";
import { EvidenceSearchForm } from "./EvidenceSearchForm";
import { EvidenceResultsTable } from "./EvidenceResultsTable";
import { useEvidenceSearch } from "../hooks/useEvidenceSearch";
import { useI18n } from "@/lib/i18n";

export function EvidenceSearchView() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialFilters = useMemo(
    () => ({
      gene: searchParams.get("gene") ?? undefined,
      variant: searchParams.get("variant") ?? undefined,
      disease: searchParams.get("disease") ?? undefined,
      pmid: searchParams.get("pmid") ?? undefined,
    }),
    [searchParams],
  );
  const {
    results,
    total,
    page,
    pageSize,
    isLoading,
    isFetching,
    error,
    filters,
    updateFilter,
    applyFilters,
    clearFilters,
    setPage,
  } = useEvidenceSearch(initialFilters);
  const { t } = useI18n();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
      <ErrorBoundary>
        <EvidenceSearchForm
          filters={filters}
          onUpdateFilter={updateFilter}
          onSearch={applyFilters}
          onClear={clearFilters}
          isSearching={isFetching}
        />
      </ErrorBoundary>

      <ErrorBoundary>
        {error ? (
          <div style={{
            borderRadius: "var(--radius-card)",
            border: "1px solid var(--color-error-border)",
            backgroundColor: "var(--color-error-bg)",
            padding: "40px 24px",
            textAlign: "center",
          }} role="alert">
            <Typography.Text strong style={{ color: "var(--color-error-text)", fontSize: 14 }}>
              {t("evidence.detail.loadError")}
            </Typography.Text>
            <br />
            <Typography.Text type="secondary" style={{ color: "var(--color-error-text)", fontSize: 12 }}>
              {error.message}
            </Typography.Text>
          </div>
        ) : (
          <EvidenceResultsTable
            results={results}
            total={total}
            page={page}
            pageSize={pageSize}
            isLoading={isLoading}
            onPageChange={setPage}
            onClear={clearFilters}
            onRowClick={(item) => {
              navigate(
                `/evidence/detail?groupId=${encodeURIComponent(item.representativeGroupId)}`,
              );
            }}
          />
        )}
      </ErrorBoundary>
    </div>
  );
}
