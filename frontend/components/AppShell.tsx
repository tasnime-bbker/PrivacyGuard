"use client";

import { createLightTheme, FluentProvider, type BrandVariants } from "@fluentui/react-components";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useI18n } from "@/lib/i18n";

const brandRamp: BrandVariants = {
  10: "#eef2ff", 20: "#dbe3ff", 30: "#b8c6ff", 40: "#94aaff", 50: "#718fff",
  60: "#4f73ff", 70: "#2457ff", 80: "#1d45cf", 90: "#17369e", 100: "#11266f",
  110: "#0c1a4a", 120: "#091230", 130: "#060b20", 140: "#030611", 150: "#020308", 160: "#010104",
};

const theme = createLightTheme(brandRamp);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { locale, setLocale, t } = useI18n();

  return (
    <FluentProvider theme={theme}>
      <div className="app-shell">
        <header className="topbar">
          <Link className="brand" href="/" aria-current={pathname === "/" ? "page" : undefined}>
            <span className="brand-mark" aria-hidden="true">PG</span>PrivacyGuard
          </Link>
          <nav className="topnav" aria-label="Main navigation">
            <Link href="/#toolkit" aria-current={pathname === "/tools" ? "true" : undefined}>Toolkit</Link>
            <Link href="/check" aria-current={pathname === "/check" ? "page" : undefined}>{t("navSelfCheck")}</Link>
            <Link href="/results" aria-current={pathname === "/results" ? "page" : undefined}>{t("navResults")}</Link>
            <Link href="/hub" aria-current={pathname === "/hub" ? "page" : undefined}>{t("navHub")}</Link>
            <Link href="/account" aria-current={pathname === "/account" ? "page" : undefined}>Account</Link>
            <div style={{ display: "inline-flex", border: "2px solid var(--ink)", marginLeft: 8 }} role="group" aria-label="Language">
              <button
                type="button"
                onClick={() => setLocale("fr")}
                style={{
                  padding: "4px 10px",
                  fontSize: 12,
                  fontWeight: 700,
                  cursor: "pointer",
                  border: 0,
                  background: locale === "fr" ? "var(--ink)" : "transparent",
                  color: locale === "fr" ? "#fff" : "var(--ink)",
                }}
              >
                FR
              </button>
              <button
                type="button"
                onClick={() => setLocale("en")}
                style={{
                  padding: "4px 10px",
                  fontSize: 12,
                  fontWeight: 700,
                  cursor: "pointer",
                  border: 0,
                  background: locale === "en" ? "var(--ink)" : "transparent",
                  color: locale === "en" ? "#fff" : "var(--ink)",
                }}
              >
                EN
              </button>
            </div>
          </nav>
        </header>
        {children}
      </div>
    </FluentProvider>
  );
}
