import { CircleHelp } from "lucide-react";
import { useI18n } from "@/lib/i18n";

interface GuideButtonProps {
  onClick: () => void;
}

/** Secondary action that opens a page's guide drawer. */
export function GuideButton({ onClick }: GuideButtonProps) {
  const { t } = useI18n();

  return (
    <button
      type="button"
      className="ls-pill ls-pill-outline"
      onClick={onClick}
      aria-label={t("pageGuide.openGuide")}
    >
      <CircleHelp size={18} strokeWidth={1.5} aria-hidden="true" />
      {t("pageGuide.help")}
    </button>
  );
}