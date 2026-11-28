import { useCallback, useEffect, useRef, useState } from "react";
import { Menu, X } from "lucide-react";
import { Sidebar } from "./Sidebar";
import { AnimatedOutlet } from "@/components/ui/PageTransition";
import { UserGuide } from "@/components/ui/UserGuide";
import { hasSeenGuide } from "@/components/ui/userGuideState";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { AccountControl } from "@/features/auth";
import "./layout.css";

export function DashboardLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const mobileButtonRef = useRef<HTMLButtonElement>(null);
  const drawerRef = useRef<HTMLDivElement>(null);
  const drawerWasOpen = useRef(false);
  const { t } = useI18n();
  const closeMobileMenu = useCallback(() => setMobileMenuOpen(false), []);
  const [guideOpen, setGuideOpen] = useState(false);

  // Auto-show guide for first-time visitors
  useEffect(() => {
    if (!hasSeenGuide()) {
      // Small delay so the page finishes rendering before Tour targets exist
      const timer = setTimeout(() => setGuideOpen(true), 600);
      return () => clearTimeout(timer);
    }
  }, []);

  // Close the drawer on Escape.
  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileMenuOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileMenuOpen]);

  // Move focus into the drawer on open and return it to the trigger on close.
  useEffect(() => {
    if (mobileMenuOpen) {
      drawerWasOpen.current = true;
      const first = drawerRef.current?.querySelector<HTMLElement>("a, button");
      first?.focus();
    } else if (drawerWasOpen.current) {
      drawerWasOpen.current = false;
      mobileButtonRef.current?.focus();
    }
  }, [mobileMenuOpen]);

  return (
    <div className="dl-root">
      <div className="dl-desktop-sidebar">
        <Sidebar onGuideOpen={() => setGuideOpen(true)} />
      </div>

      {mobileMenuOpen && (
        <div
          className="dl-drawer"
          role="dialog"
          aria-modal="true"
          aria-label={t("layout.openMenu")}
        >
          <button
            type="button"
            className="dl-drawer-scrim"
            onClick={closeMobileMenu}
            aria-label={t("layout.closeMenu")}
          />
          <div className="dl-drawer-panel" ref={drawerRef}>
            <Sidebar mobile onNavigate={closeMobileMenu} onGuideOpen={() => setGuideOpen(true)} />
          </div>
        </div>
      )}

      <main className="dl-main">
        <header className="dl-header">
          <div className="dl-header-start">
            <button
              type="button"
              className="ls-icon-btn dl-mobile-btn"
              ref={mobileButtonRef}
              onClick={() => setMobileMenuOpen((open) => !open)}
              aria-label={mobileMenuOpen ? t("layout.closeMenu") : t("layout.openMenu")}
              aria-expanded={mobileMenuOpen}
            >
              {mobileMenuOpen ? (
                <X size={20} strokeWidth={1.5} />
              ) : (
                <Menu size={20} strokeWidth={1.5} />
              )}
            </button>
          </div>

          <div className="dl-header-actions">
            <AccountControl />
            <ThemeToggle />
            <LanguageSwitcher />
          </div>
        </header>

        <div className="dl-content">
          <AnimatedOutlet />
        </div>
      </main>

      <UserGuide open={guideOpen} onClose={() => setGuideOpen(false)} />
    </div>
  );
}