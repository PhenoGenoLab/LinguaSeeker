import { useMemo, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button } from "antd";
import { WorkspaceState } from "@/components/ui/WorkspaceState";
import { Link } from "react-router-dom";
import { useEvidenceGroupDetail } from "../hooks/useEvidenceGroupDetail";
import { useI18n } from "@/lib/i18n";
import { EvidenceDetailSkeleton } from "./EvidenceDetailSkeleton";
import { findInitialEvidenceId } from "../utils/literatureRows";
import { BilingualCompareView } from "./BilingualCompareView";
import { LiteratureOverview } from "./LiteratureOverview";

type DetailViewMode = "overview" | "compare";

interface EvidenceDetailViewProps {
  groupId: string;
  initialEvidenceId?: string;
  initialView?: DetailViewMode;
}

export function EvidenceDetailView({
  groupId,
  initialEvidenceId,
  initialView = "overview",
}: EvidenceDetailViewProps) {
  const { detail, isLoading, error, isFetching, refetch } = useEvidenceGroupDetail(groupId);
  const { t } = useI18n();
  const [selectedOverrideId, setSelectedOverrideId] = useState<string | null>(
    null,
  );

  const selectedEvidenceId = useMemo(() => {
    if (!detail) {
      return null;
    }
    if (
      selectedOverrideId &&
      detail.items.some(
        (item) => item.canonical_evidence_id === selectedOverrideId,
      )
    ) {
      return selectedOverrideId;
    }
    return findInitialEvidenceId(detail, initialEvidenceId);
  }, [detail, initialEvidenceId, selectedOverrideId]);

  if (isLoading) {
    return <EvidenceDetailSkeleton />;
  }

  if (error || !detail) {
    return (
      <div className="page-stack">
        <Link to="/evidence" className="ls-pill ls-pill-outline" style={{ alignSelf: "flex-start", textDecoration: "none" }}>
          <ArrowLeft size={16} aria-hidden="true" />
          {t("evidence.detail.back")}
        </Link>
        <WorkspaceState
          kind="error"
          title={t("evidence.detail.loadError")}
          action={<Button type="primary" loading={isFetching} onClick={() => void refetch()}>{t("workspace.retry")}</Button>}
        />
      </div>
    );
  }

  return (
      initialView === "compare" ? (
        <BilingualCompareView
          detail={detail!}
          groupId={groupId}
          selectedEvidenceId={selectedEvidenceId}
          setSelectedEvidenceId={setSelectedOverrideId}
        />
      ) : (
        <LiteratureOverview detail={detail!} groupId={groupId} />
      )
  );
}
