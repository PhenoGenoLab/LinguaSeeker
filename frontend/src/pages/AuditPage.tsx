import { useState, useMemo } from "react";
import { AuditView } from "@/features/audit";
import { useI18n } from "@/lib/i18n";
import { PageHeader } from "@/components/layout/PageHeader";
import { GuideButton } from "@/components/ui/GuideButton";
import { PageGuide, type GuideSection } from "@/components/ui/PageGuide";

export function AuditPage() {
  const { t } = useI18n();
  const [guideOpen, setGuideOpen] = useState(false);

  const guideSections: GuideSection[] = useMemo(() => [
    { title: t("pageGuide.audit.s1.title"), items: [
      t("pageGuide.audit.s1.i1"), t("pageGuide.audit.s1.i2"),
      t("pageGuide.audit.s1.i3"),
    ]},
    { title: t("pageGuide.audit.s2.title"), items: [
      t("pageGuide.audit.s2.i1"), t("pageGuide.audit.s2.i2"),
      t("pageGuide.audit.s2.i3"), t("pageGuide.audit.s2.i4"),
    ]},
  ], [t]);

  return (
    <div className="page-stack">
      <PageHeader
        title={t("audit.title")}
        actions={<GuideButton onClick={() => setGuideOpen(true)} />}
      />

      <AuditView />

      <PageGuide
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
        title={t("pageGuide.audit.title")}
        sections={guideSections}
      />
    </div>
  );
}