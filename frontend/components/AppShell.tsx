"use client";

import { createLightTheme, FluentProvider, type BrandVariants } from "@fluentui/react-components";
import Link from "next/link";
import { usePathname } from "next/navigation";

const brandRamp: BrandVariants = {
  10: "#eef2ff", 20: "#dbe3ff", 30: "#b8c6ff", 40: "#94aaff", 50: "#718fff",
  60: "#4f73ff", 70: "#2457ff", 80: "#1d45cf", 90: "#17369e", 100: "#11266f",
  110: "#0c1a4a", 120: "#091230", 130: "#060b20", 140: "#030611", 150: "#020308", 160: "#010104",
};

const theme = createLightTheme(brandRamp);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <FluentProvider theme={theme}>
      <div className="app-shell">
        <header className="topbar">
          <div className="brand"><span className="brand-mark">PG</span>privacyGuard</div>
          <nav className="topnav" aria-label="Main navigation">
            <Link href="/" aria-current={pathname === "/" ? "page" : undefined}>Home</Link>
            <Link href="/check" aria-current={pathname === "/check" ? "page" : undefined}>Self-check</Link>
            <Link href="/results" aria-current={pathname === "/results" ? "page" : undefined}>Results</Link>
          </nav>
        </header>
        {children}
      </div>
    </FluentProvider>
  );
}
