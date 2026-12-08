"use client";

import { createLightTheme, FluentProvider, type BrandVariants } from "@fluentui/react-components";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

const brandRamp: BrandVariants = {
  10: "#eef2ff", 20: "#dbe3ff", 30: "#b8c6ff", 40: "#94aaff", 50: "#718fff",
  60: "#4f73ff", 70: "#2457ff", 80: "#1d45cf", 90: "#17369e", 100: "#11266f",
  110: "#0c1a4a", 120: "#091230", 130: "#060b20", 140: "#030611", 150: "#020308", 160: "#010104",
};

const theme = createLightTheme(brandRamp);

export type AccountStatus = {
  enabled: boolean;
  signed_in?: boolean;
  verified?: boolean;
  email?: string;
  age_verified?: boolean;
  role?: string;
};

const AccountStatusContext = createContext<AccountStatus | null>(null);

export function useAccountStatus() {
  return useContext(AccountStatusContext);
}

function canOpenSelfCheck(status: AccountStatus | null) {
  return status?.enabled === false || (status?.signed_in === true && status.verified === true);
}

export function SelfCheckOnly({ children }: { children: ReactNode }) {
  return canOpenSelfCheck(useAccountStatus()) ? children : null;
}

export function AppShell({ children, requireSignIn = false, accountStatus }: {
  children: ReactNode;
  requireSignIn?: boolean;
  accountStatus?: AccountStatus | null;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [loadedStatus, setLoadedStatus] = useState<AccountStatus | null>(null);
  const [statusFailed, setStatusFailed] = useState(false);
  const status = accountStatus === undefined ? loadedStatus : accountStatus;
  const canOpen = canOpenSelfCheck(status);

  useEffect(() => {
    if (accountStatus !== undefined) return;
    const controller = new AbortController();
    fetch("/api/auth/status", { cache: "no-store", signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Account status could not be checked.");
        const result: AccountStatus = await response.json();
        if (typeof result?.enabled !== "boolean") throw new Error("Account status could not be checked.");
        if (!controller.signal.aborted) setLoadedStatus(result);
      })
      .catch(() => { if (!controller.signal.aborted) setStatusFailed(true); });
    return () => controller.abort();
  }, [accountStatus]);

  useEffect(() => {
    if (requireSignIn && status && !canOpen) router.replace("/account");
  }, [requireSignIn, status, canOpen, router]);

  return (
    <AccountStatusContext.Provider value={status}>
      <FluentProvider theme={theme}>
        <div className="app-shell">
          <header className="topbar">
            <Link className="brand" href="/" aria-current={pathname === "/" ? "page" : undefined}>
              <span className="brand-mark" aria-hidden="true">PG</span>PrivacyGuard
            </Link>
            <nav className="topnav" aria-label="Main navigation">
              <Link href="/#toolkit" aria-current={pathname === "/tools" ? "true" : undefined}>Toolkit</Link>
              {canOpen && <>
                <Link href="/check" aria-current={pathname === "/check" ? "page" : undefined}>Self-check</Link>
                <Link href="/results" aria-current={pathname === "/results" ? "page" : undefined}>Results</Link>
                <Link href="/espace/tableau-de-bord" aria-current={pathname.startsWith("/espace") ? "page" : undefined}>Analysis</Link>
              </>}
              <Link href="/account" aria-current={pathname === "/account" ? "page" : undefined}>Account</Link>
            </nav>
          </header>
          {requireSignIn && !canOpen ? <main>
            <p role="status">
              {statusFailed ? "Sign-in could not be checked." : status ? "Opening Account…" : "Checking sign-in…"}
            </p>
            {statusFailed && <Link href="/account">Open Account</Link>}
          </main> : children}
        </div>
      </FluentProvider>
    </AccountStatusContext.Provider>
  );
}
