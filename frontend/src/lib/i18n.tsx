"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

export type Locale = "fr" | "en";

const STORAGE_KEY = "pg_locale";

const DICT: Record<Locale, Record<string, string>> = {
  fr: {
    appTitle: "PrivacyGuard AI",
    subtitle: "Produit, Sensibilisation & Conformité",
    navHome: "Accueil",
    navSelfCheck: "Auto-vérification",
    navResults: "Résultats",
    navHub: "Espace Vie Privée",
    navDashboard: "Tableau de bord",
    navLetters: "Lettres RGPD / INPDP",
    navReports: "Signalements & Preuves",
    navForms: "Analyseur de Formulaires",
    navTutor: "Tuteur Vie Privée",
    navSimulation: "Simulation Phishing",
    navFraud: "Inspecteur de Fraude",
    demoLogin: "Connexion Démo Synthétique",
    logout: "Déconnexion",
    privacyBadge: "Conforme RGPD / Loi 2004-63",
    authPrompt: "Connectez-vous ou lancez une session démo synthétique pour accéder aux outils.",
    backToSelfCheck: "← Auto-vérification",
    verified18: "18+ vérifié",
    unverifiedAge: "Âge non vérifié",
  },
  en: {
    appTitle: "PrivacyGuard AI",
    subtitle: "Product, Awareness & Compliance",
    navHome: "Home",
    navSelfCheck: "Self-check",
    navResults: "Results",
    navHub: "Privacy Hub",
    navDashboard: "Command Center",
    navLetters: "GDPR / INPDP Letters",
    navReports: "Reports & Evidence",
    navForms: "Form Analyzer",
    navTutor: "Privacy Tutor",
    navSimulation: "Phishing Simulation",
    navFraud: "Fraud Inspector",
    demoLogin: "Synthetic Demo Sign-In",
    logout: "Sign Out",
    privacyBadge: "GDPR / Law 2004-63 Compliant",
    authPrompt: "Sign in or start a synthetic demo session to unlock all compliance and awareness tools.",
    backToSelfCheck: "← Self-Check",
    verified18: "18+ verified",
    unverifiedAge: "Age unverified",
  },
};

interface I18nCtx {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: (key: string) => string;
  tr: (fr: string, en: string) => string;
}

const Context = createContext<I18nCtx>({
  locale: "fr",
  setLocale: () => {},
  t: (k) => k,
  tr: (fr) => fr,
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("fr");

  useEffect(() => {
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
    if (saved === "fr" || saved === "en") {
      setLocaleState(saved);
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = "ltr";
  }, [locale]);

  const setLocale = (next: Locale) => {
    setLocaleState(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(STORAGE_KEY, next);
    }
  };

  const t = (key: string) => DICT[locale][key] || DICT.fr[key] || key;
  const tr = (fr: string, en: string) => (locale === "en" ? en : fr);

  return <Context.Provider value={{ locale, setLocale, t, tr }}>{children}</Context.Provider>;
}

export function useI18n() {
  return useContext(Context);
}
