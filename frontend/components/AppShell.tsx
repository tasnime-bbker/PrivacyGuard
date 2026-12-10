"use client";

import React, { useEffect, useRef, useState } from "react";
import { createDarkTheme, createLightTheme, FluentProvider, type BrandVariants } from "@fluentui/react-components";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Search,
  ShieldAlert,
  GraduationCap,
  UserCheck,
  ChevronDown,
  ChevronUp,
  LogOut,
  LogIn,
  Lock,
  Sun,
  Moon,
} from "lucide-react";
import { apiClient, getStoredToken, setStoredToken, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { BrandLogo } from "@/components/BrandLogo";

const brandRamp: BrandVariants = {
  10: "#021716", 20: "#052b28", 30: "#073d39", 40: "#0a514b", 50: "#0c645c",
  60: "#0f766e", 70: "#0d9488", 80: "#14b8a6", 90: "#2dd4bf", 100: "#5eead4",
  110: "#99f6e4", 120: "#ccfbf1", 130: "#e6fffa", 140: "#f0fdfa", 150: "#f5fefc", 160: "#ffffff",
};

const lightTheme = createLightTheme(brandRamp);
const darkTheme = createDarkTheme(brandRamp);

const SELF_SEARCH_ROUTES = ["/check", "/candidates", "/results", "/letters", "/reports", "/tools"];
const FRAUD_ROUTES = ["/fraud", "/forms"];
const TUTOR_ROUTES = ["/tutor", "/compliance", "/simulation"];

export function AppShell({
  children,
  requireAuth = false,
}: {
  children: React.ReactNode;
  requireAuth?: boolean;
}) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const { locale, setLocale, tr } = useI18n();
  const { theme: colorMode, toggleTheme } = useTheme();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!userMenuOpen) return;
    const handlePointerDown = (event: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setUserMenuOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [userMenuOpen]);

  useEffect(() => {
    setUserMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    let active = true;
    async function loadAuth() {
      try {
        try {
          // 1. Try unified C/Supabase /api/v1/auth/me (reads Bearer or pg_access cookie)
          const me = await apiClient.me();
          if (active) setUser(me);
          return;
        } catch {
          // Ignore if not signed into v1 yet; check platform /api/auth/status too
          if (getStoredToken()) {
            setStoredToken(null);
          }
        }
        try {
          const res = await fetch("/api/auth/status", { credentials: "include" });
          if (res.ok) {
            const st = await res.json();
            if (st.enabled && st.signed_in && active) {
              setUser({
                id: st.email || "authenticated",
                email: st.email || "",
                display_name: (st.email || "User").split("@")[0],
                role: st.role || "user",
                locale: locale,
                age_verified: Boolean(st.age_verified),
              });
            }
          }
        } catch {
          // ignore network errors during initial probe
        }
      } finally {
        if (active) setCheckingAuth(false);
      }
    }
    void loadAuth();
    return () => {
      active = false;
    };
  }, [locale]);

  const handleLogout = async () => {
    setStoredToken(null);
    setUser(null);
    await Promise.allSettled([
      apiClient.logout(),
      fetch("/api/auth/logout", { method: "POST", credentials: "include" }),
    ]);
    if (pathname === "/") {
      window.location.reload();
    } else {
      router.push("/");
    }
  };

  const inSelfSearch = SELF_SEARCH_ROUTES.some((p) => pathname.startsWith(p));
  const inFraud = FRAUD_ROUTES.some((p) => pathname.startsWith(p));
  const inTutor = TUTOR_ROUTES.some((p) => pathname.startsWith(p));
  const inAccount = pathname.startsWith("/account");

  const mainSections = [
    {
      href: "/check",
      label: tr("Self-Search & Actions", "Self-Search & Actions"),
      active: inSelfSearch,
      icon: Search,
    },
    {
      href: "/fraud",
      label: tr("Inspecteur Fraude", "Fraud Inspector"),
      active: inFraud,
      icon: ShieldAlert,
    },
    {
      href: "/tutor",
      label: tr("Tuteur Vie Privée", "Privacy Tutor"),
      active: inTutor,
      icon: GraduationCap,
    },
  ];

  const selfSearchSteps = [
    { href: "/check", label: tr("1. Détails du profil", "1. Profile Details") },
    { href: "/candidates", label: tr("2. Confirmer le compte", "2. Confirm Account") },
    { href: "/results", label: tr("3. Résultats & Score", "3. Exposure Results & Score") },
    { href: "/letters", label: tr("4. Lettres RGPD", "4. GDPR Letters") },
    { href: "/reports", label: tr("5. Signalements", "5. Reports") },
  ];

  return (
    <FluentProvider theme={colorMode === "dark" ? darkTheme : lightTheme} style={{ background: "transparent", color: "inherit" }}>
      <div className="app-shell">
        <header className="topbar">
          <Link className="brand" href="/" aria-current={pathname === "/" ? "page" : undefined}>
            <BrandLogo size={36} />
            <span>PrivacyGuard</span>
          </Link>

          <nav className="topnav" aria-label={tr("Sections principales", "Main sections")}>
            {(user || pathname !== "/") &&
              mainSections.map((sec) => {
                const Icon = sec.icon;
                return (
                  <Link
                    key={sec.href}
                    href={sec.href}
                    aria-current={sec.active ? "page" : undefined}
                    className="inline-flex items-center gap-1.5"
                  >
                    <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{sec.label}</span>
                  </Link>
                );
              })}
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              title={colorMode === "dark" ? tr("Passer en mode clair", "Switch to light mode") : tr("Passer en mode sombre", "Switch to dark mode")}
              aria-label={colorMode === "dark" ? tr("Mode clair", "Light mode") : tr("Mode sombre", "Dark mode")}
              className="inline-flex items-center justify-center w-8 h-8 rounded-xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-amber-300 hover:scale-105 transition-transform cursor-pointer"
            >
              {colorMode === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>

            <div
              className="inline-flex rounded-xl border-2 border-slate-900 dark:border-slate-700 overflow-hidden bg-white dark:bg-slate-900"
              role="group"
              aria-label={tr("Langue", "Language")}
            >
              {(["fr", "en"] as const).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  onClick={() => setLocale(lang)}
                  className={`px-2.5 py-1 text-xs font-bold uppercase cursor-pointer transition-colors ${
                    locale === lang
                      ? "bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950"
                      : "text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                  }`}
                >
                  {lang}
                </button>
              ))}
            </div>

            {!checkingAuth && user ? (
              <div className="relative" ref={userMenuRef}>
                <button
                  type="button"
                  onClick={() => setUserMenuOpen((open) => !open)}
                  aria-expanded={userMenuOpen}
                  aria-haspopup="menu"
                  title={user.email}
                  className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border-2 text-xs font-bold transition-all cursor-pointer ${
                    userMenuOpen || inAccount
                      ? "border-[#0f766e] bg-teal-50 dark:bg-teal-950/60 text-[#0f766e] dark:text-teal-300"
                      : "border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 hover:border-[#0f766e]"
                  }`}
                >
                  <UserCheck className="w-3.5 h-3.5 shrink-0 text-[#0f766e] dark:text-teal-400" />
                  <span className="max-w-[130px] truncate">{user.display_name || user.email}</span>
                  {userMenuOpen ? (
                    <ChevronUp className="w-3.5 h-3.5 shrink-0 opacity-75" />
                  ) : (
                    <ChevronDown className="w-3.5 h-3.5 shrink-0 opacity-75" />
                  )}
                </button>

                {userMenuOpen && (
                  <div
                    role="menu"
                    className="absolute right-0 mt-2 w-56 rounded-2xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-[4px_4px_0_#0f766e] py-1.5 z-50"
                  >
                    <div className="px-3.5 py-2 border-b border-slate-100 dark:border-slate-800">
                      <div className="text-xs font-extrabold text-slate-900 dark:text-white truncate">
                        {user.display_name || user.email}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                        {user.email}
                      </div>
                    </div>
                    <Link
                      href="/account"
                      role="menuitem"
                      onClick={() => setUserMenuOpen(false)}
                      className={`flex items-center gap-2.5 px-3.5 py-2.5 text-xs font-bold transition-colors ${
                        inAccount
                          ? "bg-teal-50 dark:bg-teal-950/60 text-[#0f766e] dark:text-teal-300"
                          : "text-slate-800 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                      }`}
                    >
                      <UserCheck className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />
                      <span>{tr("Mon Compte", "My Account")}</span>
                    </Link>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setUserMenuOpen(false);
                        void handleLogout();
                      }}
                      className="w-full flex items-center gap-2.5 px-3.5 py-2.5 text-xs font-bold text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 transition-colors cursor-pointer text-left"
                    >
                      <LogOut className="w-4 h-4" />
                      <span>{tr("Déconnexion", "Sign out")}</span>
                    </button>
                  </div>
                )}
              </div>
            ) : !checkingAuth ? (
              <Link
                href="/#auth-panel"
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl border-2 border-slate-900 dark:border-teal-400 bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950 text-xs font-bold shadow-[2px_2px_0_#0f1722] hover:opacity-95 transition-all"
              >
                <LogIn className="w-3.5 h-3.5" />
                {tr("Connexion", "Sign in")}
              </Link>
            ) : null}
          </div>
        </header>

        {inSelfSearch && (
          <div className="subnav-bar">
            <div className="max-w-[1220px] mx-auto flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mr-1">
                {tr("Parcours Self-Search :", "Self-Search Flow:")}
              </span>
              {selfSearchSteps.map((step) => {
                const isCurrent = pathname.startsWith(step.href);
                return (
                  <Link
                    key={step.href}
                    href={step.href}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold border transition-all ${
                      isCurrent
                        ? "bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950 border-[#0f766e] dark:border-teal-400 shadow-sm"
                        : "bg-white text-slate-700 border-slate-200 hover:border-slate-900"
                    }`}
                  >
                    {step.label}
                  </Link>
                );
              })}
            </div>
          </div>
        )}

        {requireAuth && !checkingAuth && !user ? (
          <main>
            <div className="max-w-xl mx-auto mt-10 rounded-2xl border-2 border-slate-900 bg-white p-8 shadow-[6px_6px_0_#c7f241] space-y-4 pg-animate-up">
              <div className="w-12 h-12 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-[#0f766e]">
                <Lock className="w-6 h-6" />
              </div>
              <h1 className="text-xl font-extrabold text-slate-900">
                {tr("Connexion requise", "Sign in required")}
              </h1>
              <p className="text-sm text-slate-600 leading-relaxed">
                {tr(
                  "Cet espace personnel est lié à votre compte authentifié (aucune session démo synthétique). Connectez-vous ou créez votre compte pour consulter vos données, générer des lettres RGPD et suivre vos exercices.",
                  "This personal workspace reflects your authenticated account (no synthetic demo login). Sign in or create an account to access your scans, GDPR letters, fraud checks, and Tutor progress."
                )}
              </p>
              <div className="flex flex-wrap gap-3 pt-2">
                <Link
                  href="/#auth-panel"
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950 text-sm font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722]"
                >
                  <LogIn className="w-4 h-4" />
                  {tr("Se connecter / Créer un compte", "Sign in / Sign up")}
                </Link>
                <Link
                  href="/account"
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-300 bg-slate-50 hover:bg-slate-100 text-sm font-semibold text-slate-800"
                >
                  {tr("Ouvrir Mon Compte", "Open Account")}
                </Link>
              </div>
            </div>
          </main>
        ) : (
          children
        )}
      </div>
    </FluentProvider>
  );
}
