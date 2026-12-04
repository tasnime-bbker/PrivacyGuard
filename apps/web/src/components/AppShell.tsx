"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ShieldCheck,
  LayoutDashboard,
  FileText,
  FolderLock,
  ClipboardCheck,
  GraduationCap,
  MailWarning,
  ShieldAlert,
  Scale,
  LogOut,
  LogIn,
  Menu,
  X,
} from "lucide-react";
import { apiClient, getStoredToken, setStoredToken, UserProfile } from "@/lib/api-client";
import { Locale, useI18n } from "@/lib/i18n";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { locale, setLocale, t } = useI18n();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setLoadingAuth(false);
      return;
    }
    apiClient
      .me()
      .then((me) => setUser(me))
      .catch(() => setStoredToken(null))
      .finally(() => setLoadingAuth(false));
  }, []);

  const handleDemoLogin = async () => {
    const res = await apiClient.demoLogin();
    setStoredToken(res.access_token);
    setUser(res.user);
    window.location.reload();
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    window.location.reload();
  };

  const navItems = [
    { href: "/", label: t("navDashboard"), icon: LayoutDashboard, tag: "C0" },
    { href: "/letters", label: t("navLetters"), icon: FileText, tag: "C1" },
    { href: "/reports", label: t("navReports"), icon: FolderLock, tag: "C2" },
    { href: "/forms", label: t("navForms"), icon: ClipboardCheck, tag: "C3" },
    { href: "/tutor", label: t("navTutor"), icon: GraduationCap, tag: "C5" },
    { href: "/simulation", label: t("navSimulation"), icon: MailWarning, tag: "C6" },
    { href: "/fraud", label: t("navFraud"), icon: ShieldAlert, tag: "C7" },
    { href: "/compliance", label: t("navCompliance"), icon: Scale, tag: "C8" },
  ];

  const SidebarContent = () => (
    <div className="flex flex-col justify-between h-full">
      <div>
        <div className="flex items-center gap-3 px-2 py-3 border-b border-slate-800/80">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-emerald-500 flex items-center justify-center shadow-lg shadow-indigo-500/20 shrink-0">
            <ShieldCheck className="w-6 h-6 text-white" aria-hidden="true" />
          </div>
          <div>
            <h1 className="font-bold text-base tracking-tight text-white">{t("appTitle")}</h1>
            <p className="text-[11px] text-slate-400">{t("subtitle")}</p>
          </div>
        </div>

        <div className="mt-3 px-3 py-2 rounded-xl bg-indigo-950/60 border border-indigo-800/60 text-[11px] text-indigo-200 font-medium">
          {t("privacyBadge")}
        </div>

        <nav className="mt-5 space-y-1" aria-label="Navigation principale">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || (item.href !== "/" && pathname.startsWith(item.href));
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`group flex items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all focus:outline-none focus:ring-2 focus:ring-indigo-400 ${
                  active
                    ? "bg-gradient-to-r from-indigo-600 to-indigo-500 text-white shadow-md shadow-indigo-600/25"
                    : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                }`}
              >
                <span className="flex items-center gap-3 min-w-0">
                  <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                </span>
                <span
                  className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${
                    active ? "bg-white/20 text-white" : "bg-slate-800 text-slate-400 group-hover:text-slate-200"
                  }`}
                >
                  {item.tag}
                </span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="mt-6 pt-4 border-t border-slate-800/80 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor="locale-select" className="text-xs text-slate-400">
            Langue / اللغة
          </label>
          <select
            id="locale-select"
            value={locale}
            onChange={(e) => setLocale(e.target.value as Locale)}
            className="bg-slate-900 border border-slate-700 text-slate-100 text-xs rounded-lg px-2.5 py-1.5 focus:ring-2 focus:ring-indigo-500"
          >
            <option value="fr">FR — Français</option>
            <option value="en">EN — English</option>
            <option value="ar">AR — العربية (RTL)</option>
          </select>
        </div>

        {!loadingAuth && user ? (
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-3 text-xs space-y-2">
            <div className="font-semibold text-white truncate">{user.display_name}</div>
            <div className="text-slate-400 truncate">{user.email}</div>
            <div className="flex items-center gap-1.5">
              <span className="px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-800">
                {user.age_verified ? "18+ vérifié" : "Âge non vérifié"}
              </span>
              <span className="px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 uppercase">
                {user.role}
              </span>
            </div>
            <button
              onClick={handleLogout}
              className="w-full flex items-center justify-center gap-2 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              {t("logout")}
            </button>
          </div>
        ) : (
          <button
            onClick={handleDemoLogin}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-md shadow-indigo-600/20"
          >
            <LogIn className="w-4 h-4" />
            {t("demoLogin")}
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-slate-50 text-slate-900">
      {/* Mobile Header */}
      <div className="lg:hidden flex items-center justify-between px-4 py-3 bg-slate-950 text-white border-b border-slate-800">
        <div className="flex items-center gap-2 font-bold text-sm">
          <ShieldCheck className="w-5 h-5 text-indigo-400" />
          <span>{t("appTitle")}</span>
        </div>
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="p-2 rounded-lg hover:bg-slate-800"
          aria-label="Ouvrir le menu"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {/* Sidebar Desktop & Mobile Drawer */}
      <aside
        className={`${
          mobileOpen ? "fixed inset-0 z-40 block" : "hidden"
        } lg:block lg:sticky lg:top-0 lg:h-screen w-full lg:w-72 bg-slate-950 text-slate-100 p-4 shrink-0 overflow-y-auto`}
      >
        <SidebarContent />
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
    </div>
  );
}
