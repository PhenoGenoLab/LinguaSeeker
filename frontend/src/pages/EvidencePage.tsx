import { useState, useMemo } from "react";
import { EvidenceSearchView } from "@/features/evidence-search";
import { useI18n } from "@/lib/i18n";
import { PageHeader } from "@/components/layout/PageHeader";
import { GuideButton } from "@/components/ui/GuideButton";
import { PageGuide, type GuideSection } from "@/components/ui/PageGuide";

export function EvidencePage() {
  const { t } = useI18n();
  const [guideOpen, setGuideOpen] = useState(false);

  const guideSections: GuideSection[] = useMemo(() => [
    { title: t("pageGuide.evidence.s1.title"), items: [
      t("pageGuide.evidence.s1.i1"), t("pageGuide.evidence.s1.i2"),
      t("pageGuide.evidence.s1.i3"), t("pageGuide.evidence.s1.i4"),
    ]},
    { title: t("pageGuide.evidence.s2.title"), items: [
      t("pageGuide.evidence.s2.i1"), t("pageGuide.evidence.s2.i2"),
      t("pageGuide.evidence.s2.i3"), t("pageGuide.evidence.s2.i4"),
      t("pageGuide.evidence.s2.i5"), t("pageGuide.evidence.s2.i6"),
      t("pageGuide.evidence.s2.i7"), t("pageGuide.evidence.s2.i8"),
    ]},
  ], [t]);

  return (
    <div className="page-stack">
      <PageHeader
        title={t("evidence.title")}
        description={t("evidence.description")}
        actions={<GuideButton onClick={() => setGuideOpen(true)} />}
      />

      <EvidenceSearchView />

      <PageGuide
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
        title={t("pageGuide.evidence.title")}
        sections={guideSections}
      />
    </div>
  );
}