import { lazy, Suspense, useState, useMemo } from "react";
import { useParams } from "react-router-dom";
import { VariantIndexView } from "@/features/evidence-db/components/VariantIndexView";
import { VariantDetailSkeleton } from "@/features/evidence-db/components/VariantDetailSkeleton";
import { BilingualEvidenceSkeleton } from "@/features/evidence-db/components/BilingualEvidenceSkeleton";
import { useI18n } from "@/lib/i18n";
import { PageHeader } from "@/components/layout/PageHeader";
import { GuideButton } from "@/components/ui/GuideButton";
import { PageGuide, type GuideSection } from "@/components/ui/PageGuide";
import "@/features/evidence-db/evidence-db.css";

const VariantDetailView = lazy(() =>
  import("@/features/evidence-db/components/VariantDetailView").then((m) => ({ default: m.VariantDetailView })),
);
const BilingualEvidenceView = lazy(() =>
  import("@/features/evidence-db/components/BilingualEvidenceView").then((m) => ({ default: m.BilingualEvidenceView })),
);

/**
 * Evidence Database page — routes between three levels via URL params:
 *
 * L1 /evidence-db                                — variant index (all variants)
 * L2 /evidence-db/:variantSlug                   — single variant detail + references
 * L3 /evidence-db/:variantSlug/:sourceDocumentId — bilingual evidence comparison
 */
export function EvidenceDbPage() {
  const { variantSlug, sourceDocumentId } = useParams();
  const { t } = useI18n();
  const [guideOpen, setGuideOpen] = useState(false);

  const guideSections: GuideSection[] = useMemo(() => [
    { title: t("pageGuide.evidenceDb.s1.title"), items: [
      t("pageGuide.evidenceDb.s1.i1"), t("pageGuide.evidenceDb.s1.i2"),
      t("pageGuide.evidenceDb.s1.i3"), t("pageGuide.evidenceDb.s1.i4"),
    ]},
    { title: t("pageGuide.evidenceDb.s2.title"), items: [
      t("pageGuide.evidenceDb.s2.i1"), t("pageGuide.evidenceDb.s2.i2"),
      t("pageGuide.evidenceDb.s2.i3"),
    ]},
    { title: t("pageGuide.evidenceDb.s3.title"), items: [
      t("pageGuide.evidenceDb.s3.i1"), t("pageGuide.evidenceDb.s3.i2"),
      t("pageGuide.evidenceDb.s3.i3"),
    ]},
  ], [t]);

  // L3: bilingual evidence comparison
  if (variantSlug && sourceDocumentId) {
    return (
      <Suspense fallback={<BilingualEvidenceSkeleton />}>
        <BilingualEvidenceView variantSlug={variantSlug} sourceDocumentId={sourceDocumentId} />
      </Suspense>
    );
  }

  // L2: variant detail
  if (variantSlug) {
    return (
      <Suspense fallback={<VariantDetailSkeleton />}>
        <VariantDetailView variantSlug={variantSlug} />
      </Suspense>
    );
  }

  // L1: variant index — the default landing
  return (
    <div className="page-stack">
      <PageHeader
        title={t("evidenceDb.title")}
        actions={<GuideButton onClick={() => setGuideOpen(true)} />}
      />

      <VariantIndexView />

      <PageGuide
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
        title={t("pageGuide.evidenceDb.title")}
        sections={guideSections}
      />
    </div>
  );
}
