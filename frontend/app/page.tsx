"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Search,
  ShieldAlert,
  GraduationCap,
  UserCheck,
  ArrowRight,
  Lock,
  Sparkles,
  Radar,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiClient, setStoredToken, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/components/ui";

type AuthMode = "login" | "signup" | "verify-email";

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
  const [displayName, setDisplayName] = useState("");
  const [birthYear, setBirthYear] = useState("2000");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [authMsg, setAuthMsg] = useState("");
  const [authErr, setAuthErr] = useState("");
  const [activeRadarIdx, setActiveRadarIdx] = useState(0);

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
      setActiveRadarIdx((prev) => (prev + 1) % 4);
    }, 2800);
    return () => clearInterval(timer);
  }, []);

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthErr("");
    setAuthMsg("");
    setBusy(true);
    try {
      if (authEnabled) {
        if (mode === "signup") {
          const r = await fetch("/api/auth/signup", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || "Inscription impossible.");
          setMode("verify-email");
          setAuthMsg(tr("Vérifiez votre email et saisissez le code reçu.", "Check your email and enter the verification code."));
        } else if (mode === "verify-email") {
          const r = await fetch("/api/auth/verify-email", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, code }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || "Code invalide.");
          await loadSession();
          pushToast(tr("Compte vérifié et connecté !", "Account verified and signed in!"), "success");
        } else {
          const r = await fetch("/api/auth/login", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(data?.error?.message || "Identifiants invalides.");
          await loadSession();
          pushToast(tr("Connexion réussie", "Signed in"), "success");
        }
      } else {
        if (mode === "signup") {
          const res = await apiClient.signup(
            email,
            password,
            displayName.trim(),
            Number(birthYear) || 2000
          );
          setStoredToken(res.access_token);
          setUser(res.user);
          pushToast(tr("Compte créé et connecté", "Account created and signed in"), "success");
        } else {
          const res = await apiClient.login(email, password);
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
                  {tr("Accéder à mes 4 espaces", "Open my 4 workspaces")} <ArrowRight className="w-4 h-4" />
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
                      {tr("4 modules connectés à votre compte", "4 workspaces bound to your account")}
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
            className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white p-6 sm:p-8 shadow-[6px_6px_0_#0f766e] grid lg:grid-cols-2 gap-8 items-center"
          >
            <div className="space-y-4">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-50 text-[#0f766e] text-xs font-bold border border-teal-200">
                <Lock className="w-3.5 h-3.5" />
                {authEnabled
                  ? tr("Authentification Supabase active", "Supabase Authentication Active")
                  : tr("Authentification Compte Personnel", "Personal Account Authentication")}
              </div>
              <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-900">
                {tr(
                  "Connectez-vous pour accéder aux 4 espaces PrivacyGuard",
                  "Sign in to unlock all 4 PrivacyGuard workspaces"
                )}
              </h2>
              <p className="text-sm text-slate-600 leading-relaxed">
                {tr(
                  "Vos recherches Self-Search, vos lettres RGPD, vos signalements, vos analyses anti-fraude et votre progression Tuteur sont strictement rattachés à votre compte personnel.",
                  "Your self-searches, GDPR letters, fraud reports, and Tutor progress belong strictly to your personal account."
                )}
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5 sm:p-6 space-y-4">
              <div className="flex gap-1.5 bg-slate-200/80 p-1 rounded-xl w-fit">
                <button
                  type="button"
                  onClick={() => { setMode("login"); setAuthErr(""); setAuthMsg(""); }}
                  className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${mode === "login" ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
                    }`}
                >
                  {tr("Connexion", "Sign in")}
                </button>
                <button
                  type="button"
                  onClick={() => { setMode("signup"); setAuthErr(""); setAuthMsg(""); }}
                  className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${mode === "signup" ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
                    }`}
                >
                  {tr("Créer un compte", "Create account")}
                </button>
                {authEnabled && (
                  <button
                    type="button"
                    onClick={() => { setMode("verify-email"); setAuthErr(""); setAuthMsg(""); }}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${mode === "verify-email" ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
                      }`}
                  >
                    {tr("Code email", "Email code")}
                  </button>
                )}
              </div>

              <form onSubmit={handleAuthSubmit} className="space-y-3">
                {!authEnabled && mode === "signup" && (
                  <div className="grid sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        {tr("Nom complet", "Full name")}
                      </label>
                      <input
                        type="text"
                        required
                        value={displayName}
                        onChange={(e) => setDisplayName(e.target.value)}
                        placeholder={tr("Ex: Tasnime Benboubaker", "e.g. Tasnime Benboubaker")}
                        className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        {tr("Année de naissance", "Birth year")}
                      </label>
                      <input
                        type="number"
                        min={1920}
                        max={2026}
                        value={birthYear}
                        onChange={(e) => setBirthYear(e.target.value)}
                        className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm"
                      />
                    </div>
                  </div>
                )}

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="vous@exemple.com"
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm"
                  />
                </div>

                {mode !== "verify-email" && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      {tr("Mot de passe (8 caractères min.)", "Password (min 8 chars)")}
                    </label>
                    <input
                      type="password"
                      required
                      minLength={8}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm"
                    />
                  </div>
                )}

                {mode === "verify-email" && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      {tr("Code reçu par email", "Email verification code")}
                    </label>
                    <input
                      type="text"
                      required
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                      placeholder="123456"
                      className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm font-mono"
                    />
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
                  className="w-full py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 dark:hover:bg-teal-400 disabled:opacity-60 text-white dark:text-slate-950 text-sm font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722] cursor-pointer transition-all"
                >
                  {busy
                    ? tr("Traitement...", "Processing...")
                    : mode === "signup"
                      ? tr("Créer mon compte et continuer", "Create account & continue")
                      : mode === "verify-email"
                        ? tr("Valider le code email", "Verify email code")
                        : tr("Se connecter", "Sign in")}
                </button>
                {authEnabled && googleEnabled && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={async () => {
                      setAuthErr("");
                      setBusy(true);
                      try {
                        const r = await fetch("/api/auth/google/start", { method: "POST", credentials: "include" });
                        const data = await r.json().catch(() => ({}));
                        if (!r.ok || !data?.url) throw new Error(data?.error?.message || tr("Connexion Google indisponible.", "Google sign-in unavailable."));
                        window.location.assign(data.url);
                      } catch (err) {
                        setAuthErr(err instanceof Error ? err.message : tr("Connexion Google indisponible.", "Google sign-in unavailable."));
                        setBusy(false);
                      }
                    }}
                    className="w-full py-2.5 rounded-xl border-2 border-slate-300 bg-white hover:border-slate-900 text-slate-900 text-xs font-bold cursor-pointer transition-all"
                  >
                    {tr("Continuer avec Google", "Continue with Google")}
                  </button>
                )}
              </form>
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
                    className="rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white p-6 shadow-[5px_5px_0_#0f766e] flex flex-col justify-between gap-4 hover:-translate-y-1 transition-all duration-200"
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
