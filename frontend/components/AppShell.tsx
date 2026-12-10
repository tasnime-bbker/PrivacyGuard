"use client";

import { useEffect, useState, type ReactNode } from "react";
import { createDarkTheme, createLightTheme, FluentProvider, type BrandVariants } from "@fluentui/react-components";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowRight, ChevronDown, LockKeyhole, LogOut, Moon, Sun, UserRound } from "lucide-react";
import { clearStoredScan, getScanState } from "@/api/client";
import type { ScanPageState } from "@/api/types";
import { apiClient, getStoredToken, setStoredToken, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { BrandLogo } from "./BrandLogo";

const brandRamp: BrandVariants = {
  10: "#061410", 20: "#0b241c", 30: "#12372b", 40: "#1b493a", 50: "#235d4b",
  60: "#2b6b56", 70: "#337b64", 80: "#398975", 90: "#4b9d85", 100: "#63b19a",
  110: "#80c4ad", 120: "#9fd4c0", 130: "#bee5d4", 140: "#d8f0e4", 150: "#eaf8ef", 160: "#fbfdfb",
};
const lightTheme = createLightTheme(brandRamp);
const darkTheme = createDarkTheme(brandRamp);

type AuthState = { user: UserProfile | null; checking: boolean };

export function AppShell({ children, requireAuth = false, auth }: {
  children: ReactNode | ((workspace: AuthState & { scan: ScanPageState }) => ReactNode);
  requireAuth?: boolean;
  auth?: AuthState;
}) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const { locale, setLocale, tr } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const [account, setAccount] = useState<AuthState>({ user: null, checking: true });
  const [scan, setScan] = useState<ScanPageState>("start");
  const managed = auth !== undefined;
  const { user, checking } = auth ?? account;

  useEffect(() => {
    if (managed) return;
    let active = true;
    async function loadAccount() {
      let current: UserProfile | null = null;
      try {
        current = await apiClient.me();
      } catch {
        if (getStoredToken()) setStoredToken(null);
        try {
          const response = await fetch("/api/auth/status", { credentials: "include", cache: "no-store" });
          const status = response.ok ? await response.json() : null;
          if (status?.enabled && status.signed_in) {
            current = {
              id: status.email || "authenticated", email: status.email || "",
              display_name: (status.email || "User").split("@")[0], role: status.role || "user",
              locale: "fr", age_verified: Boolean(status.age_verified),
            };
          }
        } catch {
          // The signed-out state keeps personal pages gated until an account is available.
        }
      }
      if (active) setAccount({ user: current, checking: false });
    }
    void loadAccount();
    return () => { active = false; };
  }, [managed]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    void getScanState().then(
      (state) => { if (active) setScan(state); },
      () => { if (active) setScan("start"); },
    );
    return () => { active = false; };
  }, [pathname, user]);

  async function signOut() {
    await Promise.allSettled([
      apiClient.logout(),
      fetch("/api/auth/logout", { method: "POST", credentials: "include" }),
    ]);
    setStoredToken(null);
    clearStoredScan();
    if (pathname === "/") window.location.reload();
    else {
      setAccount({ user: null, checking: false });
      router.push("/");
    }
  }

  const exposureActive = ["/check", "/candidates", "/results"].includes(pathname) || pathname.startsWith("/espace");
  const fraudActive = pathname === "/fraud" || pathname === "/forms";
  const trainingActive = pathname === "/tutor" || pathname === "/simulation";
  const scanLink = scan === "ready" ? "/results" : scan === "start" ? "/check" : "/candidates";
  const signInLink = requireAuth ? "/?next=" + encodeURIComponent(pathname) + "#auth-panel" : "/#auth-panel";
  const sections = [
    ...(user ? [{ href: scanLink, title: tr("Exposition", "Exposure"), active: exposureActive }] : []),
    { href: "/fraud", title: tr("Vérifier", "Inspect"), active: fraudActive },
    { href: "/tutor", title: tr("S’entraîner", "Practise"), active: trainingActive },
    { href: "/hub", title: tr("Tous les outils", "All tools"), active: pathname === "/hub" },
  ];

  return (
    <FluentProvider theme={theme === "dark" ? darkTheme : lightTheme} style={{ background: "transparent", color: "inherit" }}>
      <div className="app-shell">
        <a className="skip-link" href="#pg-content">{tr("Aller au contenu", "Skip to content")}</a>
        <header className="site-header" data-landing={pathname === "/"}>
          <div className="site-header-inner">
            <Link className="site-brand" href="/" aria-label="PrivacyGuard">
              <BrandLogo size={29} />
              <span>PrivacyGuard</span>
            </Link>
            <nav className="site-nav" aria-label={tr("Navigation principale", "Main navigation")}>
              {sections.map(({ href, title, active }) => (
                <Link key={title} href={href} aria-current={active ? "page" : undefined}>{title}</Link>
              ))}
            </nav>
            <div className="site-controls">
              <button type="button" className="site-control" onClick={() => setLocale(locale === "fr" ? "en" : "fr")}
                aria-label={tr("Afficher en anglais", "Display in French")}>
                {locale.toUpperCase()}
              </button>
              <button type="button" className="site-control" onClick={toggleTheme}
                aria-label={theme === "dark" ? tr("Mode clair", "Light mode") : tr("Mode sombre", "Dark mode")}>
                {theme === "dark" ? <Sun size={17} /> : <Moon size={16} />}
              </button>
              {user ? (
                <details className="site-account">
                  <summary aria-label={tr("Menu du compte", "Account menu")}>
                    <UserRound size={16} aria-hidden="true" />
                    <span>{tr("Mon compte", "Account")}</span><ChevronDown size={13} aria-hidden="true" />
                  </summary>
                  <div className="site-account-menu">
                    <Link href="/account"><UserRound size={16} />{tr("Mon compte", "Account settings")}</Link>
                    <button type="button" onClick={() => void signOut()}><LogOut size={16} />{tr("Se déconnecter", "Sign out")}</button>
                  </div>
                </details>
              ) : !checking && (
                <Link className="site-sign-in" href={signInLink}>{tr("Connexion", "Sign in")}<ArrowRight size={15} /></Link>
              )}
            </div>
          </div>
        </header>

        {fraudActive && user && (
          <nav className="section-links" aria-label={tr("Outils de vérification", "Inspection tools")}>
            <Link href="/fraud" aria-current={pathname === "/fraud" ? "page" : undefined}>{tr("Messages et liens", "Messages and links")}</Link>
            <Link href="/forms" aria-current={pathname === "/forms" ? "page" : undefined}>{tr("Formulaires", "Forms")}</Link>
          </nav>
        )}

        <div id="pg-content" tabIndex={-1}>
          {requireAuth && checking ? (
            <main className="empty-page" aria-busy="true"><p role="status">{tr("Ouverture de votre espace…", "Opening your workspace…")}</p></main>
          ) : requireAuth && !user ? (
            <main className="empty-page">
              <div className="empty-state">
                <LockKeyhole size={24} />
                <h1>{tr("Connectez-vous pour continuer", "Sign in to continue")}</h1>
                <p>{tr("Vos recherches et vos activités sont réservées à votre compte.", "Your scans and activity are private to your account.")}</p>
                <Link className="pg-button" href={signInLink}>{tr("Se connecter", "Sign in")}<ArrowRight size={16} /></Link>
              </div>
            </main>
          ) : typeof children === "function" ? children({ user, checking, scan }) : children}
        </div>
      </div>
    </FluentProvider>
  );
}
