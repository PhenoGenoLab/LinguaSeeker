import { Tooltip } from "antd";
import { Moon, Sun } from "lucide-react";
import { useAppStore } from "@/stores/appStore";
import { useI18n } from "@/lib/i18n";

/** Compact theme toggle — sun/moon icon, switches light ↔ dark. */
export function ThemeToggle() {
  const mode = useAppStore((s) => s.mode);
  const setMode = useAppStore((s) => s.setMode);
  const { t } = useI18n();

  const isDark = mode === "dark";
  const tooltip = isDark ? t("theme.light") : t("theme.dark");

  return (
    <Tooltip title={tooltip}>
      <button
        type="button"
        className="ls-icon-btn"
        aria-label={tooltip}
        onClick={() => {
          document.documentElement.classList.add("theme-transitioning");
          setMode(isDark ? "light" : "dark");
          setTimeout(
            () => document.documentElement.classList.remove("theme-transitioning"),
            350,
          );
        }}
      >
        {isDark ? (
          <Sun size={18} strokeWidth={1.5} aria-hidden="true" />
        ) : (
          <Moon size={18} strokeWidth={1.5} aria-hidden="true" />
        )}
      </button>
    </Tooltip>
  );
}