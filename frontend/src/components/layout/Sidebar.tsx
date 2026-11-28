import { NavLink, useLocation } from "react-router-dom";
import { Tooltip } from "antd";
import {
  ClipboardList,
  Database,
  HelpCircle,
  MessageSquare,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
} from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

interface SidebarProps {
  /** When true, renders as a mobile overlay instead of inline. */
  mobile?: boolean;
  /** Callback when a nav link is clicked (used to close mobile overlay). */
  onNavigate?: () => void;
  /** Callback to open the user guide. */
  onGuideOpen?: () => void;
}

const NAV_ITEMS = [
  { key: "nav.evidenceDb", href: "/evidence-db", icon: Database },
  { key: "nav.chat", href: "/chat", icon: MessageSquare },
  { key: "nav.graphRag", href: "/graphrag", icon: Network },
  { key: "nav.tasks", href: "/pipeline", icon: ClipboardList },
  { key: "nav.audit", href: "/audit", icon: ShieldCheck },
] as const;

export function Sidebar({ mobile, onNavigate, onGuideOpen }: SidebarProps) {
  const { pathname } = useLocation();
  const collapsed = useAppStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useAppStore((s) => s.toggleSidebar);
  const { t } = useI18n();
  const effectiveCollapsed = mobile ? false : collapsed;

  return (
    <aside
      className={[
        "ls-sidebar",
        effectiveCollapsed ? "is-collapsed" : "",
        mobile ? "is-mobile" : "",
      ]
        .filter(Boolean)
        .join(" ")}
      aria-label={t("aria.mainNav")}
    >
      <div className="ls-brand" data-tour="brand">
        <img
          className="ls-brand-mark"
          src="https://acmg-bucket.oss-cn-shenzhen.aliyuncs.com/favicon.svg"
          alt=""
          width={28}
          height={28}
        />
        {!effectiveCollapsed && <span className="ls-brand-name">Lingua Seeker</span>}
      </div>

      <nav className="ls-nav">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const tourKey = item.href.replace("/", "nav-");
          const row = (
            <NavLink
              key={item.href}
              to={item.href}
              onClick={onNavigate}
              data-tour={tourKey}
              aria-label={effectiveCollapsed ? t(item.key) : undefined}
              className={({ isActive }) =>
                [
                  "ls-nav-row",
                  isActive || pathname.startsWith(`${item.href}/`) ? "is-active" : "",
                  effectiveCollapsed ? "is-collapsed" : "",
                ]
                  .filter(Boolean)
                  .join(" ")
              }
            >
              <span className="ls-nav-icon">
                <Icon size={20} strokeWidth={1.5} aria-hidden="true" />
              </span>
              {!effectiveCollapsed && <span className="ls-nav-label">{t(item.key)}</span>}
            </NavLink>
          );

          return effectiveCollapsed && !mobile ? (
            <Tooltip key={item.href} title={t(item.key)} placement="right">
              {row}
            </Tooltip>
          ) : (
            row
          );
        })}
      </nav>

      <div className="ls-sidebar-foot">
        {onGuideOpen && (
          <button
            type="button"
            data-tour="help-btn"
            className={["ls-nav-row", "ls-nav-button", effectiveCollapsed ? "is-collapsed" : ""]
              .filter(Boolean)
              .join(" ")}
            onClick={onGuideOpen}
            aria-label={t("nav.help")}
          >
            <span className="ls-nav-icon">
              <HelpCircle size={20} strokeWidth={1.5} aria-hidden="true" />
            </span>
            {!effectiveCollapsed && <span className="ls-nav-label">{t("nav.help")}</span>}
          </button>
        )}
        {!mobile && (
          <Tooltip
            title={collapsed ? t("layout.expandSidebar") : t("layout.collapseSidebar")}
            placement="right"
          >
            <button
              type="button"
              className={["ls-nav-row", "ls-nav-button", effectiveCollapsed ? "is-collapsed" : ""]
                .filter(Boolean)
                .join(" ")}
              onClick={toggleSidebar}
              aria-label={collapsed ? t("layout.expandSidebar") : t("layout.collapseSidebar")}
              aria-pressed={collapsed}
            >
              <span className="ls-nav-icon">
                {collapsed ? (
                  <PanelLeftOpen size={20} strokeWidth={1.5} aria-hidden="true" />
                ) : (
                  <PanelLeftClose size={20} strokeWidth={1.5} aria-hidden="true" />
                )}
              </span>
              {!effectiveCollapsed && (
                <span className="ls-nav-label">
                  {t("layout.collapseSidebar")}
                </span>
              )}
            </button>
          </Tooltip>
        )}
        {!effectiveCollapsed && (
          <p className="ls-version">Lingua Seeker v{__APP_VERSION__}</p>
        )}
      </div>
    </aside>
  );
}