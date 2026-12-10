"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, ArrowDown, LockKeyhole, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ExposureSample } from "@/components/ExposureSample";
import { MessageDrill } from "@/components/MessageDrill";
import { ToolDirectory } from "@/components/ToolDirectory";
import { apiClient, setStoredToken, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useToast } from "@/components/ui";


type AuthMode = "login" | "signup" | "recover" | "reset-password";
const signedInDestinations = new Set(["/check", "/candidates", "/results", "/fraud", "/forms", "/tutor", "/tutor?tab=training", "/tools",
  "/espace", "/espace/tableau-de-bord", "/espace/donnees", "/espace/tableau", "/espace/risque", "/espace/escroc",
  "/espace/verifier", "/espace/entrainement", "/espace/actions", "/espace/qualite", "/letters", "/reports", "/compliance"]);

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
    if (!user) return;
    const next = new URLSearchParams(window.location.search).get("next");
    if (next && signedInDestinations.has(next)) window.location.replace(next);
  }, [user]);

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

  async function signInWithGoogle() {
    setBusy(true);
    setAuthErr("");
    setAuthMsg("");
    try {
      const response = await fetch("/api/auth/google/start", { method: "POST", credentials: "include" });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.url) {
        throw new Error(data.error?.message || tr("Connexion Google indisponible.", "Google sign-in unavailable."));
      }
      window.location.assign(data.url);
    } catch (error) {
      setAuthErr(error instanceof Error ? error.message : tr("Connexion Google indisponible.", "Google sign-in unavailable."));
      setBusy(false);
    }
  }

  const switching = mode === "login" || mode === "signup";
  const authTitle = mode === "recover" ? tr("Récupérer mon compte", "Recover my account")
    : mode === "reset-password" ? tr("Choisir un nouveau mot de passe", "Set a new password")
    : tr("Votre espace privé", "Your private workspace");

  return (
    <AppShell auth={{ user, checking }}>
      <main className="landing">
        <section className="landing-hero" aria-labelledby="landing-title">
          <div className="landing-headline">
            <h1 id="landing-title">{tr("Que sait le web", "What does the web know")} <em>{tr("sur vous ?", "about you?")}</em></h1>
            <p>{tr(
              "Retrouvez vos traces publiques. Repérez les arnaques avant de cliquer.",
              "Find your public footprint. Spot scams before you click."
            )}</p>
            <div className="landing-cta">
              <Link className="pg-button" href={user ? "/check" : "/?next=%2Fcheck#auth-panel"}>
                {tr("Vérifier mon exposition", "Check my exposure")}<ArrowRight size={18} />
              </Link>
              <a className="pg-text-link" href="#tools">{tr("Explorer les outils", "Explore the tools")}<ArrowDown size={16} /></a>
            </div>
          </div>
          <ExposureSample />
        </section>

        <section className="landing-tools" id="tools" aria-labelledby="landing-tools-title">
          <p className="privacy-note">
            <ShieldAlert size={20} aria-hidden="true" />
            {tr(
              "Un escroc peut utiliser votre adresse ou le nom d’un proche pour rendre un faux message crédible.",
              "A scammer can use your address or a friend’s name to make a fake message seem real."
            )}
          </p>
          <div className="landing-section-heading">
            <h2 id="landing-tools-title">{tr("Vos outils de sécurité", "Your security tools")}</h2>
            <Link href="/hub" className="pg-text-link">{tr("Voir le catalogue", "Browse the toolkit")}<ArrowRight size={16} /></Link>
          </div>
          <div className="landing-workbench">
            <ToolDirectory guest={!user} />
            <MessageDrill />
          </div>
        </section>

        {!user && (
          <section id="auth-panel" className="access-panel" aria-labelledby="access-title">
            <div className="access-intro">
              <LockKeyhole size={26} strokeWidth={1.6} />
              <h2 id="access-title">{authTitle}</h2>
              <p>{tr("Connectez-vous pour utiliser les outils.", "Sign in to use the toolkit.")}</p>
            </div>
            <div className="access-form">
              {checking ? <p role="status">{tr("Vérification de votre session…", "Checking your session…")}</p> : (
                <>
                  {switching && (
                    <div className="access-tabs" role="group" aria-label={tr("Accès au compte", "Account access")}>
                      <button type="button" aria-pressed={mode === "login"} onClick={() => switchMode("login")} disabled={busy}>{tr("Connexion", "Sign in")}</button>
                      <button type="button" aria-pressed={mode === "signup"} onClick={() => switchMode("signup")} disabled={busy}>{tr("Créer un compte", "Create an account")}</button>
                    </div>
                  )}
                  {authEnabled && googleEnabled && switching && (
                    <>
                      <button className="pg-button pg-button-secondary access-google" type="button" disabled={busy} onClick={() => void signInWithGoogle()}>
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                          <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
                          <path fill="#34A853" d="M12 24c3.3 0 6.08-1.09 8.11-2.96l-3.88-3.05c-1.08.72-2.46 1.15-4.23 1.15-3.25 0-6-2.19-6.98-5.14H1.01v3.14C3.03 21.14 7.19 24 12 24Z" />
                          <path fill="#FBBC05" d="M5.02 14c-.25-.72-.39-1.49-.39-2.29s.14-1.57.39-2.29V6.28H1.01C.37 7.55 0 8.99 0 11.71s.37 4.16 1.01 5.43L5.02 14Z" />
                          <path fill="#EA4335" d="M12 4.58c1.8 0 3.41.62 4.68 1.84l3.51-3.51C18.07 1.12 15.29 0 12 0 7.19 0 3.03 2.86 1.01 7.14l4.01 3.14C6 6.77 8.75 4.58 12 4.58Z" />
                        </svg>
                        {tr("Continuer avec Google", "Continue with Google")}
                      </button>
                      <p className="access-divider">{tr("ou par e-mail", "or use email")}</p>
                    </>
                  )}
                  <form onSubmit={handleAuthSubmit}>
                    {!authEnabled && mode === "signup" && (
                      <div className="access-field-pair">
                        <label>{tr("Nom complet", "Full name")}<input required autoComplete="name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} /></label>
                        <label>{tr("Année de naissance", "Birth year")}<input type="number" min={1920} max={new Date().getFullYear()} value={birthYear} onChange={(e) => setBirthYear(e.target.value)} /></label>
                      </div>
                    )}
                    <label>{tr("Adresse e-mail", "Email address")}
                      <input name="email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
                    </label>
                    {mode === "reset-password" && (
                      <label>{tr("Code de récupération", "Recovery code")}
                        <input name="code" inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(e) => setCode(e.target.value)} />
                      </label>
                    )}
                    {mode !== "recover" && (
                      <label>{tr(mode === "reset-password" ? "Nouveau mot de passe" : "Mot de passe", mode === "reset-password" ? "New password" : "Password")}
                        <span className="access-password">
                          <input name="password" type={showPassword ? "text" : "password"} minLength={8} required
                            autoComplete={mode === "login" ? "current-password" : "new-password"}
                            value={password} onChange={(e) => setPassword(e.target.value)} />
                          <button type="button" onClick={() => setShowPassword((current) => !current)}>
                            {showPassword ? tr("Masquer", "Hide") : tr("Afficher", "Show")}
                          </button>
                        </span>
                      </label>
                    )}
                    {authErr && <p className="access-error" role="alert">{authErr}</p>}
                    {authMsg && <p className="access-notice" role="status">{authMsg}</p>}
                    <button type="submit" className="pg-button" disabled={busy}>
                      {busy ? tr("Un instant…", "One moment…")
                        : mode === "signup" ? tr("Créer mon compte", "Create account")
                        : mode === "recover" ? tr("Envoyer un code", "Send recovery code")
                        : mode === "reset-password" ? tr("Enregistrer", "Save new password")
                        : tr("Se connecter", "Sign in")}
                      {!busy && <ArrowRight size={16} />}
                    </button>
                    {authEnabled && mode !== "signup" && (
                      <button className="pg-text-link access-recovery" type="button" disabled={busy} onClick={() => switchMode(mode === "login" ? "recover" : "login")}>
                        {mode === "login" ? tr("Mot de passe oublié ?", "Forgot password?") : tr("Revenir à la connexion", "Back to sign in")}
                      </button>
                    )}
                  </form>
                </>
              )}
            </div>
          </section>
        )}
      </main>
    </AppShell>
  );
}
