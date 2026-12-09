"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Button, Field, Input, MessageBar } from "@fluentui/react-components";
import { UserCheck, ShieldCheck, Trash2, Save, Plus, X, ArrowRight, LogOut } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { apiClient, setStoredToken, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/components/ui";

type AccountStatus = {
  enabled: boolean;
  signed_in?: boolean;
  verified?: boolean;
  email?: string;
  requires_totp?: boolean;
  age_verified?: boolean;
  role?: string;
};
type Scan = { id: string; created_at: string; expires_at: string; archive_state: string };
type ScanJobs = { jobs: { id: string; state: string; interval_seconds: number }[]; history: { scan_id: string; finished: number; changed: number }[] };
type Mode = "login" | "signup" | "recover" | "reset-password";

async function supabaseAuthCall<T>(route: string, body?: Record<string, string>): Promise<T> {
  const response = await fetch(`/api/auth/${route}`, {
    ...(body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : {}),
    credentials: "include",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error?.message || "Authentication could not be completed.");
  }
  return response.json();
}

export default function AccountPage() {
  const { tr, setLocale: setAppLocale } = useI18n();
  const { pushToast } = useToast();

  const [account, setAccount] = useState<AccountStatus>({ enabled: false });
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [signupName, setSignupName] = useState("");
  const [signupBirthYear, setSignupBirthYear] = useState("2000");
  const [code, setCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [factor, setFactor] = useState<{ id: string; uri?: string }>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(false);

  // CRUD state for personal account data
  const [displayName, setDisplayName] = useState("");
  const [birthYear, setBirthYear] = useState("");
  const [prefLocale, setPrefLocale] = useState<"fr" | "en">("fr");
  const [phone, setPhone] = useState("");
  const [city, setCity] = useState("");
  const [employer, setEmployer] = useState("");
  const [school, setSchool] = useState("");
  const [secondaryEmails, setSecondaryEmails] = useState<string[]>([]);
  const [newSecondaryEmail, setNewSecondaryEmail] = useState("");
  const [socialHandles, setSocialHandles] = useState<string[]>([]);
  const [newHandle, setNewHandle] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);

  const [scans, setScans] = useState<Scan[]>([]);
  const [jobs, setJobs] = useState<ScanJobs>();
  const [admin, setAdmin] = useState<{ active_scans: number; archive_failures: number }>();

  const hydrateFormFromProfile = (me: UserProfile) => {
    setProfile(me);
    setDisplayName(me.display_name || "");
    setBirthYear(me.birth_year ? String(me.birth_year) : "");
    setPrefLocale(me.locale === "en" ? "en" : "fr");
    setPhone(me.phone || "");
    setCity(me.city || "");
    setEmployer(me.employer || "");
    setSchool(me.school || "");
    setSecondaryEmails(me.secondary_emails || []);
    setSocialHandles(me.social_handles || []);
  };

  async function loadAccount() {
    try {
      const status = await supabaseAuthCall<AccountStatus>("status");
      setAccount(status);
      if (status.enabled) {
        supabaseAuthCall<{ google?: boolean }>("providers")
          .then((p) => setGoogleEnabled(Boolean(p?.google)))
          .catch(() => {});
      }
      if (status.requires_totp) {
        const { factors } = await supabaseAuthCall<{ factors: { id: string; status: string }[] }>("totp");
        setFactor(factors.find((item) => item.status === "verified"));
      }
    } catch {
      setAccount({ enabled: false });
    }

    try {
      const me = await apiClient.me();
      hydrateFormFromProfile(me);
    } catch {
      setProfile(null);
    }
  }

  useEffect(() => {
    void loadAccount();
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      const confirmation = url.searchParams.get("confirmation");
      if (confirmation === "signin") {
        setMessage(tr("Email confirmé ! Connectez-vous avec votre email et mot de passe.", "Email confirmed! Sign in with your email and password."));
      } else if (confirmation === "failed") {
        setError(tr("Ce lien de confirmation a expiré ou n'a pas pu aboutir.", "This confirmation link could not be completed. If your email is already confirmed, sign in."));
      }
      if (url.searchParams.get("google") === "failed") {
        setError(tr("La connexion avec Google n'a pas abouti.", "Google sign-in could not finish. Try again."));
        url.searchParams.delete("google");
      }
      if (url.searchParams.has("confirmation")) url.searchParams.delete("confirmation");
      if (url.href !== window.location.href) {
        window.history.replaceState(window.history.state, "", url);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!account?.verified || account.requires_totp) return;
    fetch("/api/me/scans", { credentials: "include" })
      .then((r) => r.ok && r.json())
      .then((d) => { if (d) setScans(d.scans); })
      .catch(() => {});
    fetch("/api/jobs", { credentials: "include" })
      .then((r) => r.ok && r.json())
      .then((d) => { if (d) setJobs(d); })
      .catch(() => {});
    if (account.role === "admin") {
      fetch("/api/admin/summary", { credentials: "include" })
        .then((r) => r.ok && r.json())
        .then((d) => { if (d) setAdmin(d); })
        .catch(() => {});
    }
  }, [account]);

  async function perform(operation: () => Promise<void>) {
    setError("");
    setMessage("");
    setBusy(true);
    try {
      await operation();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : tr("Erreur d'authentification.", "Authentication failed."));
    } finally {
      setBusy(false);
    }
  }

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const updated = await apiClient.updateMe({
        display_name: displayName,
        locale: prefLocale,
        birth_year: birthYear ? Number(birthYear) : undefined,
        phone,
        city,
        employer,
        school,
        secondary_emails: secondaryEmails,
        social_handles: socialHandles,
      });
      hydrateFormFromProfile(updated);
      setAppLocale(prefLocale);
      pushToast(tr("Données personnelles mises à jour", "Personal account data saved"), "success");
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur de sauvegarde", "Save failed"), "error");
    } finally {
      setSavingProfile(false);
    }
  };

  const handlePurgeActivity = async () => {
    if (!window.confirm(tr("Supprimer vos lettres, signalements, audits et progression ?", "Delete all your letters, reports, form audits, and Tutor progress?"))) {
      return;
    }
    try {
      await fetch("/api/v1/auth/me/purge", { method: "DELETE", credentials: "include", headers: { Authorization: `Bearer ${window.localStorage.getItem("pg_access_token") || ""}` } });
      pushToast(tr("Historique et activités purgés", "Activity data purged"), "success");
    } catch {
      pushToast(tr("Échec de la purge", "Purge failed"), "error");
    }
  };

  const handleDeleteAccount = async () => {
    if (!window.confirm(tr("Supprimer définitivement votre compte personnel et toutes vos données ?", "Permanently delete your account and all your data?"))) {
      return;
    }
    try {
      if (account.enabled) {
        await fetch("/api/me/data", { method: "DELETE", credentials: "include" });
      }
      await apiClient.deleteAccount();
      setStoredToken(null);
      setProfile(null);
      pushToast(tr("Compte supprimé", "Account deleted"), "info");
      window.location.assign("/");
    } catch {
      pushToast(tr("Impossible de supprimer le compte", "Could not delete account"), "error");
    }
  };

  const isAuthenticated = Boolean(profile || account.signed_in);
  const hasPassword = mode === "login" || mode === "signup" || mode === "reset-password";
  const hasCode = mode === "reset-password";
  const isEntryMode = mode === "login" || mode === "signup";

  const changeMode = (nextMode: Mode) => {
    setMode(nextMode);
    setPassword("");
    setShowPassword(false);
    setCode("");
    setError("");
    setMessage("");
  };

  return (
    <AppShell>
      <main className="space-y-6 pg-animate-up">
        <div>
          <p className="landing-kicker">
            {tr("Section 04 · Mon Compte & Identité", "Section 04 · My Account & Identity")}
          </p>
          <h1 className="check-title">
            {tr("Gestion du compte & données personnelles", "Account & Personal Data Management")}
          </h1>
          <p className="check-intro">
            {tr(
              "Gérez votre profil personnel utilisé pour pré-remplir vos recherches Self-Search et lettres RGPD, configurez votre sécurité MFA et contrôlez vos données.",
              "Manage your personal profile used to pre-fill Self-Search and GDPR letters, configure MFA security, and control your data."
            )}
          </p>
        </div>

        {error && <MessageBar intent="error">{error}</MessageBar>}
        {message && <MessageBar intent="success">{message}</MessageBar>}

        {!isAuthenticated ? (
          <section className="max-w-lg rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white p-6 shadow-[5px_5px_0_#0f766e] space-y-4">
            {isEntryMode ? (
              <div className="grid grid-cols-2 gap-1.5 bg-slate-200/80 p-1 rounded-xl">
                <button
                  type="button"
                  onClick={() => changeMode("login")}
                  className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
                    mode === "login" ? "bg-slate-900 text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {tr("Connexion", "Sign in")}
                </button>
                <button
                  type="button"
                  onClick={() => changeMode("signup")}
                  className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
                    mode === "signup" ? "bg-slate-900 text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {tr("Créer un compte", "Create account")}
                </button>
              </div>
            ) : null}

            <div>
              <h2 className="text-lg font-extrabold text-slate-900 m-0">
                {mode === "signup"
                  ? tr("Créer votre compte", "Create your account")
                  : mode === "recover"
                  ? tr("Récupérer votre compte", "Recover your account")
                  : mode === "reset-password"
                  ? tr("Définir un nouveau mot de passe", "Set a new password")
                  : tr("Connexion à PrivacyGuard", "Sign in to PrivacyGuard")}
              </h2>
              {mode === "signup" && account.enabled && (
                <p className="text-xs text-slate-600 mt-1 mb-0">
                  {tr("Nous enverrons un lien de confirmation à votre adresse email.", "We’ll send a confirmation link to your email.")}
                </p>
              )}
              {mode === "recover" && (
                <p className="text-xs text-slate-600 mt-1 mb-0">
                  {tr("Nous enverrons un code de récupération à l'adresse email de votre compte.", "We’ll send a recovery code to the email on your account.")}
                </p>
              )}
              {mode === "reset-password" && (
                <p className="text-xs text-slate-600 mt-1 mb-0">
                  {tr("Saisissez votre code de récupération et choisissez un nouveau mot de passe.", "Enter your recovery code and choose a new password.")}
                </p>
              )}
            </div>

            {account.enabled && googleEnabled && isEntryMode && (
              <>
                <Button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void perform(async () => {
                      const res = await supabaseAuthCall<{ url: string }>("google/start", {});
                      if (res?.url) window.location.assign(res.url);
                    })
                  }
                >
                  {tr("Continuer avec Google", "Sign in with Google")}
                </Button>
                <div className="flex items-center gap-3 text-[11px] font-medium text-slate-500">
                  <span className="flex-1 h-px bg-slate-200" />
                  <span>{tr("ou par email", "or use email")}</span>
                  <span className="flex-1 h-px bg-slate-200" />
                </div>
              </>
            )}

            <form
              onSubmit={(event) => {
                event.preventDefault();
                void perform(async () => {
                  const cleanEmail = email.trim();
                  if (account.enabled) {
                    const res = await supabaseAuthCall<{ verification_required?: boolean }>(mode, {
                      email: cleanEmail,
                      ...(hasPassword && { password }),
                      ...(hasCode && { code }),
                    });
                    if (mode === "signup") {
                      changeMode("login");
                      if (res?.verification_required === false) {
                        await loadAccount();
                      } else {
                        setMessage(
                          tr(
                            "Vérifiez votre boîte mail et ouvrez le lien de confirmation pour finaliser l'inscription.",
                            "Check your email and open the confirmation link to finish signing up."
                          )
                        );
                      }
                    } else if (mode === "recover") {
                      changeMode("reset-password");
                      setMessage(tr("Un code de récupération a été envoyé par email.", "Recovery code sent to your email."));
                    } else if (mode === "reset-password") {
                      changeMode("login");
                      setMessage(tr("Mot de passe mis à jour. Connectez-vous avec votre nouveau mot de passe.", "Your password was updated. Sign in with your new password."));
                    } else {
                      setPassword("");
                      setShowPassword(false);
                      await loadAccount();
                    }
                  } else {
                    if (mode === "signup") {
                      const res = await apiClient.signup(cleanEmail, password, signupName, Number(signupBirthYear) || 2000);
                      setStoredToken(res.access_token);
                      await loadAccount();
                    } else {
                      const res = await apiClient.login(cleanEmail, password);
                      setStoredToken(res.access_token);
                      await loadAccount();
                    }
                  }
                });
              }}
              className="space-y-3"
            >
              {!account.enabled && mode === "signup" && (
                <div className="grid sm:grid-cols-2 gap-3">
                  <Field label={tr("Nom complet", "Full name")}>
                    <Input required value={signupName} onChange={(_, d) => setSignupName(d.value)} />
                  </Field>
                  <Field label={tr("Année de naissance", "Birth year")}>
                    <Input type="number" value={signupBirthYear} onChange={(_, d) => setSignupBirthYear(d.value)} />
                  </Field>
                </div>
              )}
              <Field label={tr("Adresse email", "Email address")}>
                <Input type="email" autoComplete="email" required value={email} onChange={(_, data) => setEmail(data.value)} />
              </Field>
              {hasCode && (
                <Field label={tr("Code de récupération", "Recovery code")}>
                  <Input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(_, data) => setCode(data.value)} />
                </Field>
              )}
              {hasPassword && (
                <Field label={mode === "reset-password" ? tr("Nouveau mot de passe", "New password") : tr("Mot de passe", "Password")}>
                  <Input
                    type={showPassword ? "text" : "password"}
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                    required
                    value={password}
                    onChange={(_, data) => setPassword(data.value)}
                    contentAfter={
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        className="text-xs font-bold text-[#0f766e] hover:underline cursor-pointer bg-transparent border-0"
                      >
                        {showPassword ? tr("Masquer", "Hide") : tr("Afficher", "Show")}
                      </button>
                    }
                  />
                </Field>
              )}

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <Button appearance="primary" type="submit" disabled={busy}>
                  {mode === "signup"
                    ? tr("Créer un compte", "Create account")
                    : mode === "recover"
                    ? tr("Envoyer le code", "Send recovery code")
                    : mode === "reset-password"
                    ? tr("Mettre à jour", "Set new password")
                    : tr("Se connecter", "Sign in")}
                </Button>
                {account.enabled && mode === "login" && (
                  <button
                    type="button"
                    onClick={() => changeMode("recover")}
                    className="text-xs font-semibold text-[#0f766e] hover:underline cursor-pointer bg-transparent border-0"
                  >
                    {tr("Mot de passe oublié ?", "Forgot password?")}
                  </button>
                )}
                {(mode === "recover" || mode === "reset-password") && (
                  <button
                    type="button"
                    onClick={() => changeMode("login")}
                    className="text-xs font-semibold text-[#0f766e] hover:underline cursor-pointer bg-transparent border-0"
                  >
                    {tr("Retour à la connexion", "Back to sign in")}
                  </button>
                )}
              </div>
            </form>
          </section>
        ) : (
          <div className="grid lg:grid-cols-3 gap-6 items-start">
            {/* LEFT 2 COLS: PERSONAL ACCOUNT CRUD */}
            <form
              onSubmit={handleSaveProfile}
              className="lg:col-span-2 rounded-3xl border-2 border-slate-900 bg-white p-6 shadow-[5px_5px_0_#12151f] space-y-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <h2 className="text-lg font-extrabold text-slate-900 flex items-center gap-2 m-0">
                  <UserCheck className="w-5 h-5 text-[#2457FF]" />
                  {tr("Profil & Coordonnées personnelles", "Personal Profile & Identifiers")}
                </h2>
                <span className="status-stamp">{profile?.email || account.email}</span>
              </div>

              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {tr("Nom complet affiché", "Display full name")}
                  </label>
                  <input
                    type="text"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-slate-50 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {tr("Année de naissance (vérification 18+)", "Birth year (18+ gate)")}
                  </label>
                  <input
                    type="number"
                    min={1920}
                    max={2026}
                    value={birthYear}
                    onChange={(e) => setBirthYear(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-slate-50 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {tr("Téléphone", "Phone number")}
                  </label>
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+216 20 000 000"
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-slate-50 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {tr("Ville", "City")}
                  </label>
                  <input
                    type="text"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="Tunis"
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-slate-50 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {tr("Employeur / Entreprise", "Employer / Organization")}
                  </label>
                  <input
                    type="text"
                    value={employer}
                    onChange={(e) => setEmployer(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-slate-50 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {tr("École / Université", "School / University")}
                  </label>
                  <input
                    type="text"
                    value={school}
                    onChange={(e) => setSchool(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl border border-slate-300 bg-slate-50 text-sm"
                  />
                </div>
              </div>

              {/* CRUD list: Secondary Emails */}
              <div className="space-y-2 pt-2 border-t border-slate-100">
                <label className="block text-xs font-bold text-slate-700">
                  {tr("Emails secondaires à surveiller", "Secondary emails to monitor")}
                </label>
                <div className="flex flex-wrap gap-2">
                  {secondaryEmails.map((em) => (
                    <span
                      key={em}
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-xs font-medium text-indigo-900"
                    >
                      {em}
                      <button
                        type="button"
                        onClick={() => setSecondaryEmails((prev) => prev.filter((x) => x !== em))}
                        className="text-indigo-600 hover:text-rose-600 cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2 max-w-md">
                  <input
                    type="email"
                    value={newSecondaryEmail}
                    onChange={(e) => setNewSecondaryEmail(e.target.value)}
                    placeholder="autre.email@exemple.com"
                    className="flex-1 px-3 py-1.5 rounded-xl border border-slate-300 bg-slate-50 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const val = newSecondaryEmail.trim().toLowerCase();
                      if (val && !secondaryEmails.includes(val)) {
                        setSecondaryEmails([...secondaryEmails, val]);
                        setNewSecondaryEmail("");
                      }
                    }}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-900 bg-white hover:bg-slate-100 text-xs font-bold cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" /> {tr("Ajouter", "Add")}
                  </button>
                </div>
              </div>

              {/* CRUD list: Social Handles */}
              <div className="space-y-2 pt-2 border-t border-slate-100">
                <label className="block text-xs font-bold text-slate-700">
                  {tr("Pseudonymes & comptes sociaux", "Usernames & social handles")}
                </label>
                <div className="flex flex-wrap gap-2">
                  {socialHandles.map((h) => (
                    <span
                      key={h}
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-100 border border-slate-300 text-xs font-medium text-slate-800"
                    >
                      {h}
                      <button
                        type="button"
                        onClick={() => setSocialHandles((prev) => prev.filter((x) => x !== h))}
                        className="text-slate-500 hover:text-rose-600 cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2 max-w-md">
                  <input
                    type="text"
                    value={newHandle}
                    onChange={(e) => setNewHandle(e.target.value)}
                    placeholder="@mon_pseudo"
                    className="flex-1 px-3 py-1.5 rounded-xl border border-slate-300 bg-slate-50 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const val = newHandle.trim();
                      if (val && !socialHandles.includes(val)) {
                        setSocialHandles([...socialHandles, val]);
                        setNewHandle("");
                      }
                    }}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-900 bg-white hover:bg-slate-100 text-xs font-bold cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" /> {tr("Ajouter", "Add")}
                  </button>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-semibold text-slate-600">{tr("Langue :", "Language:")}</span>
                  <select
                    value={prefLocale}
                    onChange={(e) => setPrefLocale(e.target.value === "en" ? "en" : "fr")}
                    className="px-2.5 py-1 rounded-lg border border-slate-300 bg-white text-xs font-semibold"
                  >
                    <option value="fr">Français</option>
                    <option value="en">English</option>
                  </select>
                </div>

                <button
                  type="submit"
                  disabled={savingProfile}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 dark:hover:bg-teal-400 disabled:opacity-60 text-white dark:text-slate-950 text-xs font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722] cursor-pointer transition-all"
                >
                  <Save className="w-4 h-4" />
                  {savingProfile ? tr("Enregistrement...", "Saving...") : tr("Enregistrer mes données", "Save personal data")}
                </button>
              </div>
            </form>

            {/* RIGHT COL: SECURITY, MFA, EXPORTS & ACCOUNT DELETION */}
            <aside className="space-y-4">
              <div className="rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white p-5 shadow-[5px_5px_0_#c7f241] space-y-3">
                <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2 m-0">
                  <ShieldCheck className="w-4 h-4 text-emerald-600" />
                  {tr("Statut & Sécurité", "Status & Security")}
                </h3>
                <div className="text-xs space-y-1.5 text-slate-700">
                  <div>
                    {tr("Âge 18+ :", "18+ Gate:")}{" "}
                    <strong>{(profile?.age_verified || account.age_verified) ? tr("Vérifié", "Verified") : tr("Non vérifié", "Pending")}</strong>
                  </div>
                  <div>
                    {tr("Rôle :", "Role:")} <strong className="uppercase">{profile?.role || account.role || "user"}</strong>
                  </div>
                </div>

                {account.enabled && account.verified && !account.requires_totp && !factor && (
                  <Button
                    disabled={busy}
                    onClick={() => void perform(async () => setFactor(await supabaseAuthCall("totp", {})))}
                  >
                    {tr("Configurer 2FA (TOTP)", "Set up two-factor authentication")}
                  </Button>
                )}

                {factor && (
                  <form
                    onSubmit={(event) => {
                      event.preventDefault();
                      void perform(async () => {
                        await supabaseAuthCall("totp/verify", { factor_id: factor.id, code });
                        setFactor(undefined);
                        setCode("");
                        await loadAccount();
                      });
                    }}
                    className="space-y-2 pt-2 border-t border-slate-200"
                  >
                    {factor.uri && (
                      <p className="text-xs">
                        <a href={factor.uri} className="text-[#0f766e] dark:text-teal-400 underline">
                          {tr("Ouvrir dans l'application d'authentification", "Open in authenticator app")}
                        </a>
                      </p>
                    )}
                    <Field label={tr("Code à 6 chiffres", "Authenticator code")}>
                      <Input inputMode="numeric" required value={code} onChange={(_, data) => setCode(data.value)} />
                    </Field>
                    <Button appearance="primary" type="submit" disabled={busy}>
                      {tr("Vérifier", "Verify")}
                    </Button>
                  </form>
                )}

                <div className="pt-2 border-t border-slate-100 flex flex-col gap-2">
                  <Link
                    href="/check"
                    className="inline-flex items-center justify-between px-3 py-2 rounded-xl bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 text-xs font-bold hover:bg-[#0f766e] transition-colors"
                  >
                    <span>{tr("Lancer Self-Search pré-rempli", "Launch pre-filled Self-Search")}</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                  {account.enabled && account.verified && !account.requires_totp && (
                    <a
                      href="/api/me/export"
                      className="inline-flex items-center justify-between px-3 py-2 rounded-xl border border-slate-300 bg-slate-50 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                    >
                      <span>{tr("Exporter mes archives JSON", "Export my account data")}</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={async () => {
                      setStoredToken(null);
                      await Promise.allSettled([
                        apiClient.logout(),
                        fetch("/api/auth/logout", { method: "POST", credentials: "include" }),
                      ]);
                      window.location.assign("/");
                    }}
                    className="inline-flex items-center justify-between px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-rose-600 hover:border-rose-600 hover:text-white text-xs font-bold text-slate-800 dark:text-slate-100 transition-colors cursor-pointer"
                  >
                    <span>{tr("Se déconnecter", "Sign out")}</span>
                    <LogOut className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {scans.length > 0 && (
                <div className="rounded-2xl border border-slate-300 bg-white p-4 space-y-2">
                  <h4 className="font-bold text-xs uppercase text-slate-600 m-0">{tr("Scans archivés", "Archived scans")}</h4>
                  {scans.map((scan) => (
                    <div key={scan.id} className="text-xs text-slate-700 flex items-center justify-between border-t border-slate-100 pt-1.5">
                      <span>{new Date(scan.created_at).toLocaleDateString()} · {scan.archive_state}</span>
                      {scan.archive_state === "complete" && (
                        <a href={`/api/results/${scan.id}/json`} className="text-[#0f766e] dark:text-teal-400 font-semibold">JSON</a>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {jobs && (
                <div className="rounded-2xl border border-slate-300 bg-white p-4 space-y-2">
                  <h4 className="font-bold text-xs uppercase text-slate-600 m-0">{tr("Scans planifiés", "Scheduled scans")}</h4>
                  <Button
                    disabled={busy}
                    onClick={() =>
                      void perform(async () => {
                        const sessionId = window.sessionStorage.getItem("privacyGuardSession");
                        if (!sessionId) throw new Error("Complete a self-check first.");
                        const response = await fetch("/api/jobs", {
                          method: "POST",
                          credentials: "include",
                          headers: { "Content-Type": "application/json" },
                          body: JSON.stringify({ session_id: sessionId, interval_days: 30 }),
                        });
                        if (!response.ok) throw new Error("The scan could not be scheduled.");
                        await loadAccount();
                      })
                    }
                  >
                    {tr("Répéter tous les 30 jours", "Repeat every 30 days")}
                  </Button>
                </div>
              )}

              {admin && (
                <div className="rounded-2xl border border-slate-300 bg-white p-4 text-xs space-y-1">
                  <h4 className="font-bold uppercase text-slate-600 m-0">Admin</h4>
                  <p>Active scans: {admin.active_scans}</p>
                  <p>Archive failures: {admin.archive_failures}</p>
                </div>
              )}

              {/* DANGER ZONE: PURGE / DELETE ACCOUNT */}
              <div className="rounded-3xl border border-rose-200 bg-rose-50/70 p-5 space-y-2.5">
                <h3 className="font-extrabold text-xs uppercase tracking-wider text-rose-900 m-0">
                  {tr("Zone de suppression (RGPD)", "Deletion & Purge (GDPR)")}
                </h3>
                <button
                  type="button"
                  onClick={handlePurgeActivity}
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-rose-300 bg-white hover:bg-rose-100 text-rose-900 text-xs font-bold cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  {tr("Purger mes activités (lettres, quiz, fraudes)", "Purge activity history")}
                </button>
                <button
                  type="button"
                  onClick={handleDeleteAccount}
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  {tr("Supprimer définitivement mon compte", "Permanently delete account")}
                </button>
              </div>
            </aside>
          </div>
        )}
      </main>
    </AppShell>
  );
}
