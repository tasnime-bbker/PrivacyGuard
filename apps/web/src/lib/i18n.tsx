"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

export type Locale = "fr" | "en" | "ar";

const DICT: Record<Locale, Record<string, string>> = {
  fr: {
    appTitle: "PrivacyGuard AI",
    subtitle: "Produit, Sensibilisation & Conformité",
    navDashboard: "Tableau de bord",
    navLetters: "Lettres RGPD / INPDP",
    navReports: "Signalements & Preuves",
    navForms: "Analyseur de Formulaires",
    navTutor: "Tuteur Vie Privée",
    navSimulation: "Simulation Phishing",
    navFraud: "Inspecteur de Fraude",
    navCompliance: "Éthique, DPIA & Registre",
    demoLogin: "Connexion Démo Synthétique",
    logout: "Déconnexion",
    privacyBadge: "C0–C8 • Conforme RGPD / Loi 2004-63",
    authPrompt: "Connectez-vous ou lancez une session démo synthétique pour accéder aux outils.",
  },
  en: {
    appTitle: "PrivacyGuard AI",
    subtitle: "Product, Awareness & Compliance",
    navDashboard: "Command Center",
    navLetters: "GDPR / INPDP Letters",
    navReports: "Reports & Evidence",
    navForms: "Form Analyzer",
    navTutor: "Privacy Tutor",
    navSimulation: "Phishing Simulation",
    navFraud: "Fraud Inspector",
    navCompliance: "Ethics, DPIA & Register",
    demoLogin: "Synthetic Demo Sign-In",
    logout: "Sign Out",
    privacyBadge: "C0–C8 • GDPR / Law 2004-63 Compliant",
    authPrompt: "Sign in or start a synthetic demo session to unlock all compliance and awareness tools.",
  },
  ar: {
    appTitle: "PrivacyGuard AI",
    subtitle: "المنتج، التوعية والامتثال القانوني",
    navDashboard: "لوحة القيادة",
    navLetters: "طلبات المحو والولوج",
    navReports: "الإبلاغ وملفات الإثبات",
    navForms: "محلل الاستمارات",
    navTutor: "المرافق التربوي",
    navSimulation: "محاكاة التصيد",
    navFraud: "فاحص الرسائل المشبوهة",
    navCompliance: "الأخلاقيات والسجل القانوني",
    demoLogin: "دخول تجريبي افتراضي",
    logout: "تسجيل الخروج",
    privacyBadge: "C0–C8 • متوافق مع القانون 2004-63 و RGPD",
    authPrompt: "قم بتسجيل الدخول أو استخدام الحساب التجريبي الافتراضي للوصول إلى جميع الأدوات.",
  },
};

interface I18nCtx {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: (key: string) => string;
  dir: "ltr" | "rtl";
}

const Context = createContext<I18nCtx>({
  locale: "fr",
  setLocale: () => {},
  t: (k) => k,
  dir: "ltr",
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocale] = useState<Locale>("fr");
  const dir = locale === "ar" ? "rtl" : "ltr";

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = dir;
  }, [locale, dir]);

  const t = (key: string) => DICT[locale][key] || DICT.fr[key] || key;

  return <Context.Provider value={{ locale, setLocale, t, dir }}>{children}</Context.Provider>;
}

export function useI18n() {
  return useContext(Context);
}
