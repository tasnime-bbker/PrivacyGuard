"use client";

import React, { useEffect, useRef, useState } from "react";
import { Button, Checkbox, Field, Input, MessageBar } from "@fluentui/react-components";
import { LockClosedRegular, SearchRegular, ShieldKeyholeRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { ScanJourney } from "@/components/ScanJourney";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import { CheckStoppedError } from "../../src/api/client";
import { useI18n } from "@/lib/i18n";

function ScanForm() {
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

  async function publicOnly() {
    if (!session || loading) return;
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
  }

  return (
    <main className="scan-page scan-start">
      <header className="pg-page-heading scan-start-heading">
        <h1>{tr("Vérifier mon exposition", "Check my exposure")}</h1>
          <p>{tr("Indiquez le nom sous lequel vos profils et publications apparaissent.", "Enter the name that appears on your profiles and posts.")}</p>
        <ScanJourney current="details" />
      </header>
      <div className="check-layout">
        <section className="pg-panel check-details" aria-label={tr("Vos informations", "Your details")}>
          <form onSubmit={runCheck} className="scan-fields">
            <Field label={tr("Nom complet", "Full name")} required>
              <Input autoComplete="off" required value={name} disabled={loading}
                onChange={(_, data) => setName(data.value)} />
            </Field>
            <Field label={tr("Adresse e-mail", "Email address")} required
              hint={verifiedEmail && !useTestEmail ? tr("Adresse vérifiée de votre compte", "Verified account email") : undefined}>
              <Input type="email" autoComplete="email" required value={email} disabled={loading}
                readOnly={!authReady || Boolean(verifiedEmail && !useTestEmail)}
                onChange={(_, data) => setEmail(data.value)} />
            </Field>
            <div className="scan-choices">
              <Checkbox checked={consent} disabled={loading} onChange={(_, data) => setConsent(data.checked === true)}
                label={tr("J’autorise une recherche sur mes propres données.", "I agree to a search of my own information.")} />
              {(archiveAvailable || (localTesting && verifiedEmail)) && (
                <details>
                  <summary>{tr("Options de recherche", "Scan options")}</summary>
                  {localTesting && verifiedEmail && (
                    <Checkbox checked={useTestEmail} disabled={loading}
                      label={tr("Utiliser un autre e-mail pour le test local", "Use a different email for local testing")}
                      onChange={(_, data) => {
                        setUseTestEmail(data.checked === true);
                        if (data.checked !== true) setEmail(verifiedEmail);
                      }} />
                  )}
                  {archiveAvailable && (
                    <Checkbox checked={cloudArchive} disabled={loading}
                      label={tr("Conserver une copie privée chiffrée dans mon compte", "Save a private, encrypted copy to my account")}
                      onChange={(_, data) => setCloudArchive(data.checked === true)} />
                  )}
                </details>
              )}
            </div>
            {error && <MessageBar intent="error">{error}</MessageBar>}
            <div className="scan-form-actions">
              <Button appearance="primary" type="submit" icon={<SearchRegular />} disabled={!authReady || !consent || loading}>
                {loading ? tr("Recherche en cours…", "Searching…") : tr("Trouver mes profils", "Find my profiles")}
              </Button>
              {error && session && (
                <Button type="button" disabled={loading || !consent} onClick={() => void publicOnly()}>
                  {tr("Recherche publique seulement", "Public search only")}
                </Button>
              )}
            </div>
          </form>
          <WorkflowProgress key={session} enabled={Boolean(session)} working={loading} onStopRequested={() => {
            stopRequested.current = true;
            setError("");
          }} />
        </section>

        <aside className="pg-panel scan-sidebar" aria-labelledby="password-check">
          <ShieldKeyholeRegular className="text-[var(--blue)] text-2xl" />
          <h2 id="password-check">{tr("Un mot de passe a-t-il fuité ?", "Has a password leaked?")}</h2>
          <p>{tr("Cherchez un mot de passe dans les fuites connues.", "Look up a password in known breaches.")}</p>
          <details className="mt-4">
            <summary>{tr("Vérifier un mot de passe", "Check a password")}</summary>
            <Field label={tr("Mot de passe", "Password")} className="mb-3">
              <Input type="password" autoComplete="off" contentBefore={<LockClosedRegular />}
                value={password} onChange={(_, data) => setPassword(data.value)} />
            </Field>
            <p className="mb-3">{tr("La vérification envoie seulement le début de son empreinte.", "The check sends only the first part of its hash.")}</p>
            <Button appearance="primary" disabled={!password || passwordStatus === tr("Vérification en cours...", "Checking…")}
              onClick={() => void checkPassword()}>{tr("Vérifier", "Check")}</Button>
            {passwordStatus && <MessageBar className="mt-3" intent={passwordLeaked === true ? "warning" : passwordLeaked === false ? "success" : "info"}>
              {passwordStatus}
            </MessageBar>}
          </details>
        </aside>
      </div>
    </main>
  );
}

export default function SelfCheckPage() {
  return <AppShell requireAuth><ScanForm /></AppShell>;
}
