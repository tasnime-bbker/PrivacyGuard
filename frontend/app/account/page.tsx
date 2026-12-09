"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Button, Field, Input, MessageBar } from "@fluentui/react-components";
import { UserCheck, ShieldCheck, Trash2, Save, Plus, X, ArrowRight } from "lucide-react";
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
type Mode = "login" | "signup" | "verify-email" | "recover" | "reset-password";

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
      const sp = new URLSearchParams(window.location.search);
      if (sp.get("google") === "failed") {
        setError(tr("La connexion avec Google n'a pas abouti.", "Google sign-in could not be completed."));
      } else if (sp.get("confirmation") === "failed") {
        setError(tr("La confirmation de votre adresse email a expiré.", "Email confirmation link expired or invalid."));
      } else if (sp.get("confirmation") === "signin") {
        setMessage(tr("Email confirmé ! Connectez-vous pour continuer.", "Email confirmed! Sign in to continue."));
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
  const hasCode = mode === "verify-email" || mode === "reset-password";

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
            <h2 className="text-lg font-extrabold text-slate-900">
              {tr("Connexion ou création de compte", "Sign in or create an account")}
            </h2>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void perform(async () => {
                  if (account.enabled) {
                    await supabaseAuthCall(mode, {
                      email,
                      ...(hasPassword && { password }),
                      ...(hasCode && { code }),
                    });
                    setPassword("");
                    setCode("");
                    if (mode === "signup") {
                      setMode("verify-email");
                      setMessage(tr("Vérifiez votre email pour le code de confirmation.", "Check your email for the verification code."));
                    } else if (mode === "recover") {
                      setMode("reset-password");
                      setMessage(tr("Vérifiez votre email pour le code de récupération.", "Check your email for the recovery code."));
                    } else if (mode === "reset-password") {
                      setMode("login");
                      setMessage(tr("Mot de passe mis à jour.", "Your password was updated."));
                    } else {
                      await loadAccount();
                    }
                  } else {
                    if (mode === "signup") {
                      const res = await apiClient.signup(email, password, signupName, Number(signupBirthYear) || 2000);
                      setStoredToken(res.access_token);
                      await loadAccount();
                    } else {
                      const res = await apiClient.login(email, password);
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
              <Field label="Email">
                <Input type="email" autoComplete="email" required value={email} onChange={(_, data) => setEmail(data.value)} />
              </Field>
              {hasPassword && (
                <Field label={tr("Mot de passe", "Password")}>
                  <Input
                    type="password"
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                    required
                    value={password}
                    onChange={(_, data) => setPassword(data.value)}
                  />
                </Field>
              )}
              {hasCode && (
                <Field label={tr("Code email", "Email code")}>
                  <Input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(_, data) => setCode(data.value)} />
                </Field>
              )}

              <div className="flex flex-wrap gap-2 pt-2">
                <Button appearance="primary" type="submit" disabled={busy}>
                  {mode === "signup"
                    ? tr("Créer un compte", "Create account")
                    : mode === "verify-email"
                    ? tr("Vérifier email", "Verify email")
                    : mode === "recover"
                    ? tr("Envoyer code", "Send code")
                    : mode === "reset-password"
                    ? tr("Valider nouveau mot de passe", "Set new password")
                    : tr("Se connecter", "Sign in")}
                </Button>
                {mode !== "login" && <Button onClick={() => setMode("login")}>{tr("Connexion", "Sign in")}</Button>}
                {mode === "login" && <Button onClick={() => setMode("signup")}>{tr("Créer un compte", "Create account")}</Button>}
                {account.enabled && mode === "login" && (
                  <>
                    <Button onClick={() => setMode("verify-email")}>{tr("Code email", "Verify code")}</Button>
                    <Button onClick={() => setMode("recover")}>{tr("Mot de passe oublié", "Forgot password")}</Button>
                  </>
                )}
              </div>
              {account.enabled && googleEnabled && (
                <div className="pt-2 border-t border-slate-200">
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
                    {tr("Continuer avec Google", "Continue with Google")}
                  </Button>
                </div>
              )}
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
