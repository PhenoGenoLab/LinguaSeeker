import { useSearchParams, Navigate } from "react-router-dom";
import { EvidenceDetailView } from "@/features/evidence-search";
import { useI18n } from "@/lib/i18n";
import { PageHeader } from "@/components/layout/PageHeader";

export function EvidenceDetailPage() {
  const { t } = useI18n();
  const [searchParams] = useSearchParams();
  const evidenceId = searchParams.get("evidenceId") ?? undefined;
  const groupId = searchParams.get("groupId");
  const view = searchParams.get("view");

  if (!groupId) {
    return <Navigate to="/evidence" replace />;
  }

  const isCompareView = view === "compare";

  return (
    <div className="page-stack">
      <PageHeader
        className="no-print"
        title={isCompareView ? t("evidenceDetail.compareTitle") : t("evidenceDetail.title")}
        description={
          isCompareView
            ? t("evidenceDetail.compareDescription")
            : t("evidenceDetail.description")
        }
      />

      <EvidenceDetailView
        groupId={groupId}
        initialEvidenceId={evidenceId}
        initialView={isCompareView ? "compare" : "overview"}
      />
    </div>
  );
}