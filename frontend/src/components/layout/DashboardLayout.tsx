import { useEffect, useRef, useState } from "react";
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
  const drawerRef = useRef<HTMLDialogElement>(null);
  const { t } = useI18n();
  const [guideOpen, setGuideOpen] = useState(false);

  // Auto-show guide for first-time visitors
  useEffect(() => {
    if (!hasSeenGuide()) {
      // Small delay so the page finishes rendering before Tour targets exist
      const timer = setTimeout(() => setGuideOpen(true), 600);
      return () => clearTimeout(timer);
    }
  }, []);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 1024px)");
    const closeOnDesktop = () => {
      if (desktop.matches) drawerRef.current?.close();
    };
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  const closeMobileMenu = () => drawerRef.current?.close();

  return (
    <div className="dl-root">
      <div className="dl-desktop-sidebar">
        <Sidebar onGuideOpen={() => setGuideOpen(true)} />
      </div>

      <dialog
        id="mobile-navigation"
        className="dl-drawer-panel"
        aria-label={t("aria.mainNav")}
        ref={drawerRef}
        onClose={() => setMobileMenuOpen(false)}
        onClick={(event) => {
          if (event.target === event.currentTarget) closeMobileMenu();
        }}
      >
        <Sidebar
          mobile
          onNavigate={closeMobileMenu}
          onGuideOpen={() => {
            closeMobileMenu();
            setGuideOpen(true);
          }}
        />
        <button
          type="button"
          className="ls-icon-btn dl-drawer-close"
          aria-label={t("layout.closeMenu")}
          onClick={closeMobileMenu}
        >
          <X size={20} strokeWidth={1.5} />
        </button>
      </dialog>

      <main className="dl-main">
        <header className="dl-header">
          <div className="dl-header-start">
            <button
              type="button"
              className="ls-icon-btn dl-mobile-btn"
              onClick={() => {
                drawerRef.current?.showModal();
                setMobileMenuOpen(true);
              }}
              aria-label={t("layout.openMenu")}
              aria-controls="mobile-navigation"
              aria-expanded={mobileMenuOpen}
            >
              <Menu size={20} strokeWidth={1.5} />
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