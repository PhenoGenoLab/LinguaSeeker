import { useMemo } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "antd";
import { ErrorBoundary } from "@/components/ui/ErrorBoundary";
import { WorkspaceState } from "@/components/ui/WorkspaceState";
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
    <div className="page-stack">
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
          <WorkspaceState
            kind="error"
            title={t("evidence.search.loadError")}
            action={<Button type="primary" loading={isFetching} onClick={applyFilters}>{t("workspace.retry")}</Button>}
          />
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
