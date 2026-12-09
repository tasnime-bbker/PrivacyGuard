"use client";

import React, { useEffect, useRef, useState } from "react";
import { Button, Checkbox, Field, Input, MessageBar } from "@fluentui/react-components";
import { LockClosedRegular, MailRegular, SearchRegular, ShieldKeyholeRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import { CheckStoppedError } from "../../src/api/client";
import { apiClient } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

export default function SelfCheckPage() {
  const { tr } = useI18n();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [verifiedEmail, setVerifiedEmail] = useState("");
  const [authReady, setAuthReady] = useState(false);
  const [localTesting, setLocalTesting] = useState(false);
  const [useTestEmail, setUseTestEmail] = useState(false);
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [session, setSession] = useState("");
  const [cloudArchive, setCloudArchive] = useState(false);
  const [archiveAvailable, setArchiveAvailable] = useState(false);
  const [variants, setVariants] = useState<string[]>([]);
  const stopRequested = useRef(false);

  // Integrated HIBP k-anonymity password breach check
  const [password, setPassword] = useState("");
  const [passwordStatus, setPasswordStatus] = useState("");
  const [passwordLeaked, setPasswordLeaked] = useState<boolean | null>(null);

  useEffect(() => {
    fetch("/api/auth/status", { credentials: "include" })
      .then((response) => {
        if (!response.ok) throw new Error("Could not check account status.");
        return response.json();
      })
      .then((status) => {
        if (status.enabled && (!status.verified || !status.email || status.requires_totp)) {
          window.location.assign("/account");
          return;
        }
        if (status.enabled) {
          setVerifiedEmail(status.email);
          setEmail(status.email);
        }
        setAuthReady(true);
      })
      .catch(() => setError(tr("Impossible de vérifier votre compte.", "Could not check your PrivacyGuard account.")));

    apiClient
      .me()
      .then((me) => {
        if (me.display_name) setName((prev) => prev || me.display_name);
      })
      .catch(() => {});

    fetch("/api/health")
      .then((response) => response.json())
      .then((health) => {
        setArchiveAvailable(health.services?.archive === "supabase");
        setLocalTesting(health.local_testing === true);
      })
      .catch(() => {});
  }, []);

  async function checkPassword() {
    setPasswordStatus(tr("Vérification en cours...", "Checking…"));
    setPasswordLeaked(null);
    try {
      const bytes = new TextEncoder().encode(password);
      setPassword("");
      const hashed = new Uint8Array(await crypto.subtle.digest("SHA-1", bytes));
      bytes.fill(0);
      const hash = Array.from(hashed, (byte) => byte.toString(16).padStart(2, "0"))
        .join("")
        .toUpperCase();
      const response = await fetch(`https://api.pwnedpasswords.com/range/${hash.slice(0, 5)}`, {
        headers: { "Add-Padding": "true" },
        credentials: "omit",
        referrerPolicy: "no-referrer",
      });
      if (!response.ok) throw new Error("Could not check password.");
      const match = (await response.text())
        .split(/\r?\n/)
        .map((line) => line.split(":"))
        .find(([suffix]) => suffix === hash.slice(5));
      const count = Number(match?.[1] ?? 0);
      setPasswordLeaked(count > 0);
      setPasswordStatus(
        count > 0
          ? tr(
              `Alerte : ce mot de passe apparaît dans ${count.toLocaleString()} fuites connues. Changez-le immédiatement.`,
              `Found in ${count.toLocaleString()} breach entries. Change it immediately.`
            )
          : tr(
              "Aucune fuite détectée dans Pwned Passwords (k-anonymat).",
              "No matches found in Pwned Passwords (k-anonymity)."
            )
      );
    } catch {
      setPasswordLeaked(null);
      setPasswordStatus(
        tr("Vérification mot de passe indisponible hors ligne.", "The password check is unavailable.")
      );
    }
  }

  async function runCheck(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!authReady || loading) return;
    setLoading(true);
    setError("");
    setSession("");
    stopRequested.current = false;
    try {
      const { sessionId } = await api.verifyIdentity({ name, email, useTestEmail });
      setSession(sessionId);
      if (archiveAvailable) {
        const response = await fetch(`/api/session/${encodeURIComponent(sessionId)}/consent`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cloud_archive: cloudArchive }),
        });
        if (!response.ok) throw new Error("Could not save the archive choice.");
      }
      await Promise.all([
        api.startExposureSearch(consent).catch(() => {}),
        api.discoverCandidates(consent),
      ]);
      if (!stopRequested.current) window.location.assign("/candidates");
    } catch (reason) {
      if (!stopRequested.current && !(reason instanceof CheckStoppedError)) {
        setError(
          reason instanceof Error
            ? reason.message
            : tr("La découverte de profils n'a pas abouti.", "Profile discovery could not be completed.")
        );
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell>
      <main>
        <div className="page-grid">
          <section className="rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white p-6 sm:p-7 shadow-[5px_5px_0_#0f766e] space-y-4">
            <p className="landing-kicker">
              {tr("SECTION 01 · SELF-SEARCH (DONNÉES PERSO)", "SECTION 01 · SELF-SEARCH (PERSONAL DATA)")}
            </p>
            <h1 className="check-title">
              {tr("Vos données personnelles, votre contrôle.", "Your details, your decision.")}
            </h1>
            <p className="check-intro">
              {tr(
                "Saisissez votre nom et votre email pour rechercher vos profils sociaux correspondants et expositions publiques, puis confirmez uniquement les comptes que vous contrôlez.",
                "Enter your name and email to find possible matching social profiles and public web results, then confirm only accounts you control."
              )}
            </p>

            <form onSubmit={runCheck} className="space-y-4">
              <div className="ledger">
                <div className="ledger-row">
                  <span>01 / {tr("NOM COMPLET", "FULL NAME")}</span>
                  <Field>
                    <Input
                      aria-label={tr("Nom complet", "Full name")}
                      autoComplete="name"
                      required
                      value={name}
                      onChange={(_, data) => setName(data.value)}
                    />
                  </Field>
                  <span className="status-stamp">{tr("Requis", "Required")}</span>
                </div>
                <div className="ledger-row">
                  <span>02 / EMAIL</span>
                  <Field>
                    <Input
                      aria-label={tr("E-mail", "Email")}
                      type="email"
                      autoComplete="email"
                      contentBefore={<MailRegular />}
                      required
                      readOnly={!authReady || Boolean(verifiedEmail && !useTestEmail)}
                      value={email}
                      onChange={(_, data) => setEmail(data.value)}
                    />
                  </Field>
                  <span className="status-stamp">
                    {verifiedEmail && !useTestEmail ? tr("Vérifié", "Verified") : tr("Requis", "Required")}
                  </span>
                </div>
              </div>

              {localTesting && verifiedEmail && (
                <Checkbox
                  size="medium"
                  checked={useTestEmail}
                  label={tr("Utiliser un autre e-mail pour le test local", "Use a different email for local testing")}
                  onChange={(_, data) => {
                    const enabled = data.checked === true;
                    setUseTestEmail(enabled);
                    if (!enabled) setEmail(verifiedEmail);
                  }}
                />
              )}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  disabled={name.trim().length < 2}
                  onClick={async () => {
                    const response = await fetch("/api/name-variants", {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ name }),
                    });
                    if (response.ok) {
                      setVariants((await response.json()).variants.filter((variant: string) => variant !== name));
                    }
                  }}
                >
                  {tr("Suggérer des variantes orthographiques", "Suggest alternate spellings")}
                </Button>
                {variants.map((variant) => (
                  <Button
                    key={variant}
                    type="button"
                    onClick={() => {
                      setName(variant);
                      setVariants([]);
                    }}
                  >
                    {variant}
                  </Button>
                ))}
              </div>

              <Checkbox
                className="consent-check"
                checked={consent}
                onChange={(_, data) => setConsent(data.checked === true)}
                label={tr(
                  "Ce sont bien mes informations et j'autorise une recherche ponctuelle sur mes propres comptes uniquement.",
                  "These are my details, and I authorize a one-time search for my own possible accounts."
                )}
              />
              {archiveAvailable && (
                <Checkbox
                  className="consent-check"
                  checked={cloudArchive}
                  onChange={(_, data) => setCloudArchive(data.checked === true)}
                  label={tr(
                    "Enregistrer une copie privée chiffrée de ce scan dans mon compte.",
                    "Save a private copy of this scan in my account."
                  )}
                />
              )}

              {error && (
                <MessageBar intent="error" style={{ marginTop: 12 }}>
                  {error}
                </MessageBar>
              )}

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <Button
                  appearance="primary"
                  type="submit"
                  icon={<SearchRegular />}
                  disabled={!authReady || !consent || loading}
                >
                  {loading
                    ? tr("Recherche & Découverte en cours...", "Starting account review")
                    : tr("Trouver mes comptes (IDCrawl + Web)", "Find my accounts")}
                </Button>

                {error && (
                  <Button
                    type="button"
                    disabled={loading}
                    onClick={async () => {
                      setLoading(true);
                      setError("");
                      try {
                        await api.searchExposure(consent);
                        if (!stopRequested.current) window.location.assign("/results");
                      } catch (reason) {
                        if (!stopRequested.current && !(reason instanceof CheckStoppedError)) {
                          setError(tr("La recherche publique a échoué.", "The public search could not be completed."));
                        }
                      } finally {
                        setLoading(false);
                      }
                    }}
                  >
                    {tr("Continuer avec la recherche publique seule", "Continue with public search only")}
                  </Button>
                )}
              </div>
            </form>

            <WorkflowProgress
              key={session}
              enabled={Boolean(session)}
              working={loading}
              onStopRequested={() => {
                stopRequested.current = true;
                setError("");
              }}
            />
          </section>

          {/* RIGHT SIDEBAR: HIBP K-ANONYMITY PASSWORD BREACH CHECK */}
          <aside className="summary-panel space-y-4" aria-labelledby="password-check">
            <div className="flex items-center gap-2 font-extrabold text-sm uppercase tracking-wide text-slate-900">
              <ShieldKeyholeRegular className="w-5 h-5 text-[#0f766e] dark:text-teal-400" />
              <h2 id="password-check" className="m-0 text-sm font-extrabold">
                {tr("Vérification Mot de Passe (HIBP)", "Check a Password (HIBP)")}
              </h2>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              {tr(
                "Votre navigateur hache le mot de passe en local et n'envoie que les 5 premiers caractères SHA-1 (k-anonymat strict) pour vérifier s'il a fuité.",
                "Your browser hashes locally and sends only the first 5 SHA-1 characters to Pwned Passwords (k-anonymity)."
              )}
            </p>
            <Field label={tr("Mot de passe à vérifier", "Password")}>
              <Input
                type="password"
                autoComplete="off"
                contentBefore={<LockClosedRegular />}
                value={password}
                onChange={(_, data) => setPassword(data.value)}
              />
            </Field>
            <Button
              appearance="primary"
              disabled={!password || passwordStatus === tr("Vérification en cours...", "Checking…")}
              onClick={() => void checkPassword()}
            >
              {tr("Tester ce mot de passe", "Check password")}
            </Button>
            {passwordStatus && (
              <div
                role="status"
                className={`p-3 rounded-xl text-xs font-semibold border ${
                  passwordLeaked === true
                    ? "bg-rose-50 border-rose-200 text-rose-900"
                    : passwordLeaked === false
                    ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                    : "bg-slate-50 border-slate-200 text-slate-700"
                }`}
              >
                {passwordStatus}
              </div>
            )}
          </aside>
        </div>
      </main>
    </AppShell>
  );
}
