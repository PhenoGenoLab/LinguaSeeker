import { Tooltip } from "antd";
import { Globe } from "lucide-react";
import { useAppStore } from "@/stores/appStore";
import { useI18n } from "@/lib/i18n";

/**
 * Compact language toggle.
 * Renders "EN" / "中" with a globe icon in a 36px pill.
 */
export function LanguageSwitcher() {
  const locale = useAppStore((s) => s.locale);
  const setLocale = useAppStore((s) => s.setLocale);
  const { t } = useI18n();

  const nextLabel = locale === "zh" ? "EN" : "中";
  const tooltip = locale === "zh" ? t("lang.switchToEn") : t("lang.switchToZh");

  return (
    <Tooltip title={tooltip}>
      <button
        type="button"
        className="ls-pill ls-pill-ghost lg-switcher"
        aria-label={tooltip}
        onClick={() => setLocale(locale === "zh" ? "en" : "zh")}
      >
        <Globe size={18} strokeWidth={1.5} aria-hidden="true" />
        {nextLabel}
      </button>
    </Tooltip>
  );
}