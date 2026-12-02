import { GraphRagView } from "@/features/graphrag";
import { PageHeader } from "@/components/layout/PageHeader";
import { useI18n } from "@/lib/i18n";

export function GraphRagPage() {
  const { t } = useI18n();

  return (
    <div className="page-stack">
      <PageHeader
        title={t("graphRag.title")}
        description={t("graphRag.exploreDescription")}
      />
      <GraphRagView />
    </div>
  );
}