"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Search,
  ShieldAlert,
  GraduationCap,
  UserCheck,
  ArrowRight,
  Sparkles,
  Radar,
  ShieldCheck,
  Mail,
  KeyRound,
  LayoutDashboard,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { BrandLogo } from "@/components/BrandLogo";
import { apiClient, setStoredToken, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/components/ui";

type AuthMode = "login" | "signup" | "recover" | "reset-password";

export default function LandingPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authEnabled, setAuthEnabled] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [checking, setChecking] = useState(true);

  const [mode, setMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [displayName, setDisplayName] = useState("");
  const [birthYear, setBirthYear] = useState("2000");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [authMsg, setAuthMsg] = useState("");
  const [authErr, setAuthErr] = useState("");
  const [activeRadarIdx, setActiveRadarIdx] = useState(0);

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode);
    setPassword("");
    setShowPassword(false);
    setCode("");
    setAuthErr("");
    setAuthMsg("");
  };

  const loadSession = async () => {
    try {
      const statusRes = await fetch("/api/auth/status", { credentials: "include" }).catch(() => null);
      const statusJson = statusRes && statusRes.ok ? await statusRes.json() : { enabled: false };
      setAuthEnabled(Boolean(statusJson?.enabled));
      if (statusJson?.enabled) {
        fetch("/api/auth/providers", { credentials: "include" })
          .then((r) => (r.ok ? r.json() : {}))
          .then((p: { google?: boolean }) => setGoogleEnabled(Boolean(p?.google)))
          .catch(() => {});
      }

      try {
        const me = await apiClient.me();
        setUser(me);
        return;
      } catch {
        setUser(null);
      }

      if (statusJson?.enabled && statusJson?.signed_in) {
        setUser({
          id: statusJson.email || "authenticated",
          email: statusJson.email || "",
          display_name: (statusJson.email || "User").split("@")[0],
          role: statusJson.role || "user",
          locale: "fr",
          age_verified: Boolean(statusJson.age_verified),
        });
      }
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    void loadSession();
  }, []);

  useEffect(() => {
    const timer = setInterval(() => {
      setActiveRadarIdx((prev) => (prev + 1) % 5);
    }, 2800);
    return () => clearInterval(timer);
  }, []);

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthErr("");
    setAuthMsg("");
    setBusy(true);
    const cleanEmail = email.trim();
    try {
      if (authEnabled) {
        if (mode === "signup") {
          const r = await fetch("/api/auth/signup", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: cleanEmail, password }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || tr("Inscription impossible.", "Sign up could not be completed."));
          switchMode("login");
          if (data?.verification_required === false) {
            await loadSession();
            pushToast(tr("Compte créé et connecté", "Account created and signed in"), "success");
          } else {
            setAuthMsg(
              tr(
                "Vérifiez votre boîte mail et cliquez sur le lien de confirmation pour activer votre compte.",
                "Check your email and open the confirmation link to finish signing up."
              )
            );
          }
        } else if (mode === "recover") {
          const r = await fetch("/api/auth/recover", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: cleanEmail }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || tr("Envoi impossible.", "Recovery request failed."));
          switchMode("reset-password");
          setAuthMsg(
            tr(
              "Un code de récupération a été envoyé à votre adresse email.",
              "We sent a recovery code to the email on your account."
            )
          );
        } else if (mode === "reset-password") {
          const r = await fetch("/api/auth/reset-password", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: cleanEmail, code, password }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || tr("Réinitialisation impossible.", "Password reset failed."));
          switchMode("login");
          setAuthMsg(
            tr(
              "Mot de passe mis à jour. Connectez-vous avec votre nouveau mot de passe.",
              "Your password was updated. Sign in with your new password."
            )
          );
        } else {
          const r = await fetch("/api/auth/login", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: cleanEmail, password }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || tr("Identifiants invalides.", "Invalid credentials."));
          setPassword("");
          setShowPassword(false);
          await loadSession();
          pushToast(tr("Connexion réussie", "Signed in"), "success");
        }
      } else {
        if (mode === "signup") {
          const res = await apiClient.signup(
            cleanEmail,
            password,
            displayName.trim(),
            Number(birthYear) || 2000
          );
          setStoredToken(res.access_token);
          setUser(res.user);
          pushToast(tr("Compte créé et connecté", "Account created and signed in"), "success");
        } else {
          const res = await apiClient.login(cleanEmail, password);
          setStoredToken(res.access_token);
          setUser(res.user);
          pushToast(tr("Connexion réussie", "Signed in"), "success");
        }
      }
    } catch (err) {
      setAuthErr(err instanceof Error ? err.message : tr("Erreur d'authentification", "Authentication failed"));
    } finally {
      setBusy(false);
    }
  };

  const radarItems = [
    {
      num: "01",
      title: tr("Self-Search & Actions", "Self-Search & Actions"),
      status: tr("Exposition & Mots de passe", "Exposure & Passwords"),
      detail: tr("Recherche web, scraping consenti, résultats & lettres RGPD", "Web discovery, consented scraping, results & GDPR letters"),
    },
    {
      num: "02",
      title: tr("Inspecteur Fraude & Formulaires", "Fraud & Form Inspector"),
      status: tr("Email • Message • Lien • Formulaire", "Email • Message • Link • Form"),
      detail: tr("Localisation des parties suspectes + type d'attaque & score", "Pinpoints suspicious fragments + attack type & risk score"),
    },
    {
      num: "03",
      title: tr("Tuteur Vie Privée", "Privacy Tutor"),
      status: tr("24 Cours • Quiz • Lab Phishing", "24 Lessons • Quizzes • Phishing Lab"),
      detail: tr("Assistant IA sourcé + 8 scénarios pratiques de phishing", "Grounded AI tutor + 8 hands-on phishing scenarios"),
    },
    {
      num: "04",
      title: tr("Mon espace d'analyse", "My analysis space"),
      status: tr("Risque • Escroc • Entraînement", "Risk • Scammer • Training"),
      detail: tr("Ce qui est exposé sur vous, votre score de risque et quoi faire", "What is exposed about you, your risk score and what to do"),
    },
    {
      num: "05",
      title: tr("Mon Compte", "My Account"),
      status: tr("Identifiants & Contrôle", "Identity & Controls"),
      detail: tr("Gestion complète de vos données personnelles, MFA & export", "Full personal data management, MFA, export & deletion"),
    },
  ];

  const workspaceSections = [
    {
      num: "01",
      href: "/check",
      title: tr("Self-Search & Passage à l'action", "Self-Search & Action Flow"),
      badge: tr("Données perso • Mot de passe • Scraping • RGPD", "Personal data • Password • Scraping • GDPR"),
      desc: tr(
        "Vérifiez votre exposition (nom, email, mot de passe HIBP), confirmez vos profils sociaux, analysez les résultats puis générez vos lettres RGPD ou signalements.",
        "Check your public exposure (name, email, HIBP password check), confirm social accounts, inspect results, then send GDPR letters or incident reports."
      ),
      icon: Search,
      accent: "bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950",
      quickLinks: [
        { href: "/check", label: tr("Lancer Self-Search", "Start Self-Search") },
        { href: "/results", label: tr("Voir Résultats", "View Results") },
        { href: "/letters", label: tr("Lettres RGPD", "GDPR Letters") },
        { href: "/reports", label: tr("Signalements", "Reports") },
      ],
    },
    {
      num: "02",
      href: "/fraud",
      title: tr("Inspecteur de Fraude & Formulaires", "Fraud & Form Inspector"),
      badge: tr("Email • Message • Lien • Capture • Formulaire", "Email • Message • Link • Capture • Form"),
      desc: tr(
        "Agent d'inspection qui détecte exactement les parties suspectes (objet, émetteur, corps d'e-mail, liens piégés, champs de formulaire) et identifie le type d'attaque avec score.",
        "AI inspector locating suspicious fragments (email subject, sender, body, links, form inputs) and identifying attack types with risk scoring."
      ),
      icon: ShieldAlert,
      accent: "bg-rose-600 text-white",
      quickLinks: [
        { href: "/fraud", label: tr("Inspecter Email / Msg / Lien", "Inspect Email / Msg / Link") },
        { href: "/forms", label: tr("Auditer un Formulaire", "Audit a Form") },
      ],
    },
    {
      num: "03",
      href: "/tutor",
      title: tr("Tuteur Vie Privée & Lab Phishing", "Privacy Tutor & Phishing Lab"),
      badge: tr("Assistant IA • 24 Cours • 8 Scénarios Phishing", "AI Assistant • 24 Lessons • 8 Phishing Drills"),
      desc: tr(
        "Apprenez les réflexes cybersécurité, entraînez-vous dans le simulateur anti-phishing sans risque, posez vos questions à l'assistant IA et consultez le volet conformité.",
        "Build security habits through guided lessons, multi-question quizzes, a safe phishing lab, and an offline privacy assistant."
      ),
      icon: GraduationCap,
      accent: "bg-emerald-600 text-white",
      quickLinks: [
        { href: "/tutor", label: tr("Ouvrir Tuteur Vie Privée", "Open Privacy Tutor") },
        { href: "/tutor?tab=training", label: tr("Lab Phishing", "Phishing Lab") },
      ],
    },
    {
      num: "04",
      href: "/account",
      title: tr("Mon Compte & Identité", "My Account & Identity"),
      badge: tr("Profil • Identifiants • Sécurité MFA • Export", "Profile • Identifiers • Security • Export"),
      desc: tr(
        "Créez, modifiez ou supprimez vos données de profil personnel (nom, emails, téléphone, ville, employeur, pseudos), gérez votre mot de passe, 2FA et exports.",
        "Create, update, or delete your personal profile details (name, emails, phone, city, handles), manage MFA security, and export/purge data."
      ),
      icon: UserCheck,
      accent: "bg-slate-900 text-white",
      quickLinks: [{ href: "/account", label: tr("Gérer mon compte", "Manage account") }],
    },
    {
      num: "05",
      href: "/espace/tableau-de-bord",
      title: tr("Mon espace d'analyse", "My analysis space"),
      badge: tr("Score de risque • Ce qu'un escroc sait • Plan d'action • Entraînement", "Risk score • What a scammer knows • Action plan • Training"),
      desc: tr(
        "Après votre self-search, l'analyse masque vos données, vous confirmez ce qui vous concerne, puis vous voyez votre score de risque, ce qu'un escroc pourrait faire et les actions pour réduire votre exposition.",
        "After your self-search, the analysis masks your data, you confirm what is about you, then you see your risk score, what a scammer could do and the actions to reduce your exposure."
      ),
      icon: LayoutDashboard,
      accent: "bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950",
      quickLinks: [
        { href: "/espace/tableau-de-bord", label: tr("Ouvrir mon espace", "Open my space") },
        { href: "/espace/risque", label: tr("Mon risque", "My risk") },
      ],
      wide: true,
    },
  ];

  return (
    <AppShell>
      <main className="landing-main space-y-12">
        {/* HERO SECTION */}
        <section className="toolkit-hero">
          <div className="landing-copy pg-animate-up">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border-2 border-slate-900 bg-[#c7f241] text-slate-950 text-xs font-extrabold uppercase tracking-wider mb-5 shadow-[2px_2px_0_#0f1722]">
              <Sparkles className="w-3.5 h-3.5" />
              {tr("Atelier Protection & Vie Privée", "Privacy & Security Studio")}
            </div>
            <h1>
              {tr(
                "Voyez ce qui vous expose. Bloquez les fraudes. Agissez.",
                "See what exposes you. Stop fraud. Take action."
              )}
            </h1>
            <p className="landing-description">
              {tr(
                "Une plateforme unifiée pilotée par IA locale pour auditer votre empreinte numérique, inspecter vos e-mails, messages et formulaires suspects, et exercer vos droits RGPD & INPDP.",
                "A unified local-AI workspace to audit your public footprint, pinpoint fraud across emails, messages, and forms, and exercise your privacy rights."
              )}
            </p>

            <div className="flex flex-wrap gap-3">
              {user ? (
                <a className="landing-action" href="#sections-hub">
                  {tr("Accéder à mes 5 espaces", "Open my 5 workspaces")} <ArrowRight className="w-4 h-4" />
                </a>
              ) : (
                <a className="landing-action" href="#auth-panel">
                  {tr("Se connecter / Créer un compte", "Sign in / Create account")} <ArrowRight className="w-4 h-4" />
                </a>
              )}
            </div>
          </div>

          {/* ANIMATED PRIVACY RADAR STUDIO PREVIEW */}
          <div className="pg-animate-up-delay-1 pg-float">
            <div className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-[#0f1722] text-white p-6 shadow-[8px_8px_0_#0f766e] space-y-5 relative overflow-hidden">
              <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                <div className="flex items-center gap-2.5">
                  <div className="relative w-9 h-9 rounded-xl bg-slate-900 border border-slate-700 flex items-center justify-center">
                    <Radar className="w-5 h-5 text-[#c7f241] pg-radar-sweep" />
                  </div>
                  <div>
                    <div className="text-xs font-bold tracking-wider uppercase text-[#c7f241]">
                      {tr("Moniteur PrivacyGuard", "PrivacyGuard Monitor")}
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {tr("5 modules connectés à votre compte", "5 workspaces bound to your account")}
                    </div>
                  </div>
                </div>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-950 border border-emerald-700 text-[11px] font-semibold text-emerald-300">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 pg-pulse-dot" />
                  {tr("Actif", "Live")}
                </span>
              </div>

              <div className="space-y-2.5">
                {radarItems.map((item, idx) => {
                  const isHighlighted = idx === activeRadarIdx;
                  return (
                    <div
                      key={item.num}
                      className={`p-3.5 rounded-2xl border transition-all duration-300 ${isHighlighted
                          ? "bg-slate-800/90 border-[#c7f241] translate-x-1"
                          : "bg-slate-900/50 border-slate-800/80 opacity-80"
                        }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          <span className="font-mono text-xs font-bold text-[#c7f241]">{item.num}</span>
                          <span className="text-sm font-bold text-white">{item.title}</span>
                        </div>
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-md bg-slate-950 text-slate-300 border border-slate-700">
                          {item.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-1 pl-7">{item.detail}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        {/* AUTH PANEL OR 4 WORKSPACE SECTIONS */}
        {!checking && !user ? (
          <section
            id="auth-panel"
            className="rounded-3xl overflow-hidden border-2 border-slate-900 dark:border-teal-500/40 bg-white dark:bg-[#111827] shadow-[8px_8px_0_#0f766e] grid lg:grid-cols-12"
          >
            {/* LEFT OBSIDIAN EDITORIAL PANEL */}
            <div className="lg:col-span-5 relative overflow-hidden bg-[#0f1722] text-white p-7 sm:p-10 flex flex-col justify-between gap-8 border-b-2 lg:border-b-0 lg:border-r-2 border-slate-900 dark:border-slate-800">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 -right-24 w-64 h-64 rounded-full bg-teal-500/20 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-24 -left-16 w-56 h-56 rounded-full bg-[#c7f241]/10 blur-3xl"
              />

              <div className="relative space-y-5">
                <div className="flex items-center gap-3">
                  <BrandLogo size={40} />
                  <span className="font-mono text-[11px] font-bold uppercase tracking-[0.18em] text-[#c7f241]">
                    PrivacyGuard
                  </span>
                </div>

                <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-white leading-tight m-0">
                  {tr(
                    "Connectez-vous pour accéder à votre espace personnel de sécurité",
                    "Sign in to unlock your personal security toolkit"
                  )}
                </h2>

                <p className="text-sm text-slate-300 leading-relaxed m-0">
                  {tr(
                    "Vos recherches Self-Search, vos lettres RGPD, vos signalements, vos analyses anti-fraude et votre progression Tuteur sont strictement rattachés à votre compte personnel.",
                    "Your self-searches, GDPR letters, fraud reports, and Tutor progress belong strictly to your personal account."
                  )}
                </p>
              </div>

              <div className="relative pt-5 border-t border-slate-800/90 flex items-center justify-between gap-3">
                <div className="inline-flex items-center gap-2.5 text-xs text-teal-300 font-semibold">
                  <span className="w-8 h-8 rounded-xl bg-teal-500/15 border border-teal-500/30 flex items-center justify-center shrink-0">
                    <ShieldCheck className="w-4 h-4 text-[#c7f241]" />
                  </span>
                  <span>{tr("Espace chiffré & strictement personnel", "Private, account-bound workspace")}</span>
                </div>
                <span className="w-2.5 h-2.5 rounded-full bg-[#c7f241] pg-pulse-dot shrink-0" />
              </div>
            </div>

            {/* RIGHT AUTH FORM PANEL */}
            <div className="lg:col-span-7 p-6 sm:p-10 flex flex-col justify-center">
              <div className="w-full max-w-md mx-auto space-y-5">
                {(mode === "login" || mode === "signup") && (
                  <div className="grid grid-cols-2 gap-1.5 bg-slate-100 dark:bg-slate-800/80 p-1.5 rounded-2xl border border-slate-200 dark:border-slate-700">
                    <button
                      type="button"
                      onClick={() => switchMode("login")}
                      className={`px-4 py-2 rounded-xl text-xs font-bold cursor-pointer transition-all ${
                        mode === "login"
                          ? "bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 shadow-sm"
                          : "text-slate-600 dark:text-slate-300 hover:text-slate-900"
                      }`}
                    >
                      {tr("Connexion", "Sign in")}
                    </button>
                    <button
                      type="button"
                      onClick={() => switchMode("signup")}
                      className={`px-4 py-2 rounded-xl text-xs font-bold cursor-pointer transition-all ${
                        mode === "signup"
                          ? "bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 shadow-sm"
                          : "text-slate-600 dark:text-slate-300 hover:text-slate-900"
                      }`}
                    >
                      {tr("Créer un compte", "Create account")}
                    </button>
                  </div>
                )}

                {(mode === "recover" || mode === "reset-password") && (
                  <div className="space-y-1">
                    <h3 className="text-lg font-extrabold text-slate-900 m-0">
                      {mode === "recover"
                        ? tr("Récupérer votre compte", "Recover your account")
                        : tr("Nouveau mot de passe", "Set a new password")}
                    </h3>
                    <p className="text-xs text-slate-600 m-0">
                      {mode === "recover"
                        ? tr("Nous allons vous envoyer un code de récupération par email.", "We’ll send a recovery code to the email on your account.")
                        : tr("Saisissez le code reçu et choisissez un nouveau mot de passe.", "Enter your recovery code and choose a new password.")}
                    </p>
                  </div>
                )}

                {authEnabled && googleEnabled && (mode === "login" || mode === "signup") && (
                  <>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={async () => {
                        setAuthErr("");
                        setAuthMsg("");
                        setBusy(true);
                        try {
                          const r = await fetch("/api/auth/google/start", { method: "POST", credentials: "include" });
                          const data = await r.json().catch(() => ({}));
                          if (!r.ok || !data?.url) {
                            throw new Error(data?.error?.message || tr("Connexion Google indisponible.", "Google sign-in unavailable."));
                          }
                          window.location.assign(data.url);
                        } catch (err) {
                          setAuthErr(err instanceof Error ? err.message : tr("Connexion Google indisponible.", "Google sign-in unavailable."));
                          setBusy(false);
                        }
                      }}
                      className="w-full py-2.5 px-4 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-slate-900 dark:hover:border-teal-400 hover:shadow-sm text-slate-900 dark:text-slate-100 text-xs font-bold cursor-pointer transition-all inline-flex items-center justify-center gap-2.5"
                    >
                      <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                        <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
                        <path fill="#34A853" d="M12 24c3.3 0 6.08-1.09 8.11-2.96l-3.88-3.05c-1.08.72-2.46 1.15-4.23 1.15-3.25 0-6-2.19-6.98-5.14H1.01v3.14C3.03 21.14 7.19 24 12 24Z" />
                        <path fill="#FBBC05" d="M5.02 14c-.25-.72-.39-1.49-.39-2.29s.14-1.57.39-2.29V6.28H1.01C.37 7.55 0 8.99 0 11.71s.37 4.16 1.01 5.43L5.02 14Z" />
                        <path fill="#EA4335" d="M12 4.58c1.8 0 3.41.62 4.68 1.84l3.51-3.51C18.07 1.12 15.29 0 12 0 7.19 0 3.03 2.86 1.01 7.14l4.01 3.14C6 6.77 8.75 4.58 12 4.58Z" />
                      </svg>
                      {tr("Continuer avec Google", "Sign in with Google")}
                    </button>
                    <div className="flex items-center gap-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      <span className="flex-1 h-px bg-slate-200 dark:bg-slate-700" />
                      <span>{tr("ou par email", "or use email")}</span>
                      <span className="flex-1 h-px bg-slate-200 dark:bg-slate-700" />
                    </div>
                  </>
                )}

                <form onSubmit={handleAuthSubmit} className="space-y-4">
                  {!authEnabled && mode === "signup" && (
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-xs font-bold text-slate-700 mb-1.5">
                          {tr("Nom complet", "Full name")}
                        </label>
                        <input
                          type="text"
                          required
                          value={displayName}
                          onChange={(e) => setDisplayName(e.target.value)}
                          placeholder={tr("Ex: Tasnime Benboubaker", "e.g. Tasnime Benboubaker")}
                          className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white text-sm focus:outline-none focus:border-[#0f766e] focus:ring-4 focus:ring-teal-500/15 transition-all"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-slate-700 mb-1.5">
                          {tr("Année de naissance", "Birth year")}
                        </label>
                        <input
                          type="number"
                          min={1920}
                          max={2026}
                          value={birthYear}
                          onChange={(e) => setBirthYear(e.target.value)}
                          className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white text-sm focus:outline-none focus:border-[#0f766e] focus:ring-4 focus:ring-teal-500/15 transition-all"
                        />
                      </div>
                    </div>
                  )}

                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">
                      {tr("Adresse email", "Email address")}
                    </label>
                    <div className="relative">
                      <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                      <input
                        type="email"
                        autoComplete="email"
                        required
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="vous@exemple.com"
                        className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-300 bg-white text-sm focus:outline-none focus:border-[#0f766e] focus:ring-4 focus:ring-teal-500/15 transition-all"
                      />
                    </div>
                  </div>

                  {mode === "reset-password" && (
                    <div>
                      <label className="block text-xs font-bold text-slate-700 mb-1.5">
                        {tr("Code de récupération", "Recovery code")}
                      </label>
                      <input
                        type="text"
                        inputMode="numeric"
                        autoComplete="one-time-code"
                        required
                        value={code}
                        onChange={(e) => setCode(e.target.value)}
                        placeholder="123456"
                        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white text-sm font-mono focus:outline-none focus:border-[#0f766e] focus:ring-4 focus:ring-teal-500/15 transition-all"
                      />
                    </div>
                  )}

                  {mode !== "recover" && (
                    <div>
                      <label className="block text-xs font-bold text-slate-700 mb-1.5">
                        {mode === "reset-password"
                          ? tr("Nouveau mot de passe", "New password")
                          : tr("Mot de passe", "Password")}
                      </label>
                      <div className="relative">
                        <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                        <input
                          type={showPassword ? "text" : "password"}
                          autoComplete={mode === "login" ? "current-password" : "new-password"}
                          required
                          minLength={8}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="••••••••"
                          className="w-full pl-10 pr-20 py-2.5 rounded-xl border border-slate-300 bg-white text-sm focus:outline-none focus:border-[#0f766e] focus:ring-4 focus:ring-teal-500/15 transition-all"
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword((prev) => !prev)}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 px-2 py-1 rounded-md text-[11px] font-bold text-[#0f766e] hover:bg-teal-50 dark:hover:bg-teal-950 cursor-pointer transition-colors"
                        >
                          {showPassword ? tr("Masquer", "Hide") : tr("Afficher", "Show")}
                        </button>
                      </div>
                    </div>
                  )}

                  {authErr && (
                    <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs font-semibold text-rose-800">
                      {authErr}
                    </div>
                  )}
                  {authMsg && (
                    <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800">
                      {authMsg}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full py-3 px-4 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 dark:hover:bg-teal-400 hover:-translate-y-0.5 active:translate-y-0 disabled:opacity-60 text-white dark:text-slate-950 text-sm font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722] cursor-pointer transition-all inline-flex items-center justify-center gap-2"
                  >
                    <span>
                      {busy
                        ? tr("Traitement...", "Processing...")
                        : mode === "signup"
                          ? tr("Créer mon compte", "Create account")
                          : mode === "recover"
                            ? tr("Envoyer le code", "Send recovery code")
                            : mode === "reset-password"
                              ? tr("Mettre à jour le mot de passe", "Set new password")
                              : tr("Se connecter", "Sign in")}
                    </span>
                    {!busy && <ArrowRight className="w-4 h-4" />}
                  </button>

                  {authEnabled && (
                    <div className="flex items-center justify-between pt-1 text-xs">
                      {mode === "login" ? (
                        <button
                          type="button"
                          onClick={() => switchMode("recover")}
                          className="font-semibold text-[#0f766e] hover:underline cursor-pointer"
                        >
                          {tr("Mot de passe oublié ?", "Forgot password?")}
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => switchMode("login")}
                          className="font-semibold text-[#0f766e] hover:underline cursor-pointer"
                        >
                          {tr("Retour à la connexion", "Back to sign in")}
                        </button>
                      )}
                    </div>
                  )}
                </form>
              </div>
            </div>
          </section>
        ) : user ? (
          <section id="sections-hub" className="space-y-5 pg-animate-up">
            <div>
              <h2 className="text-2xl font-black text-slate-900">
                {tr("Choisissez votre espace de protection", "Choose your workspace")}
              </h2>
            </div>

            <div className="grid md:grid-cols-2 gap-5">
              {workspaceSections.map((sec) => {
                const Icon = sec.icon;
                return (
                  <div
                    key={sec.num}
                    className={`rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white p-6 shadow-[5px_5px_0_#0f766e] flex flex-col justify-between gap-4 hover:-translate-y-1 transition-all duration-200${sec.wide ? " md:col-span-2" : ""}`}
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className={`w-11 h-11 rounded-2xl flex items-center justify-center ${sec.accent}`}>
                          <Icon className="w-5 h-5" />
                        </div>
                        <span className="font-mono text-xs font-extrabold px-2.5 py-1 rounded-lg bg-[#c7f241] text-slate-950 border border-slate-900">
                          Section {sec.num}
                        </span>
                      </div>
                      <div>
                        <h3 className="text-lg font-extrabold text-slate-900">{sec.title}</h3>
                        <div className="text-[11px] font-semibold text-[#0f766e] dark:text-teal-400 mt-0.5">{sec.badge}</div>
                      </div>
                      <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{sec.desc}</p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-slate-100">
                      {sec.quickLinks.map((ql, idx) => (
                        <Link
                          key={ql.href}
                          href={ql.href}
                          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold transition-colors ${idx === 0
                              ? "bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 hover:bg-[#0f766e]"
                              : "bg-slate-100 text-slate-800 hover:bg-slate-200"
                            }`}
                        >
                          {ql.label}
                          {idx === 0 && <ArrowRight className="w-3.5 h-3.5" />}
                        </Link>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        ) : null}
      </main>
    </AppShell>
  );
}
