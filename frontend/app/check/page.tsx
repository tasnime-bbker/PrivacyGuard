"use client";

import { useRef, useState } from "react";
import { Button, Checkbox, Field, Input, MessageBar, Text } from "@fluentui/react-components";
import { MailRegular, SearchRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import { CheckStoppedError } from "../../src/api/client";
import { useI18n } from "@/lib/i18n";

export default function SelfCheckPage() {
  const { tr } = useI18n();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [session, setSession] = useState("");
  const stopRequested = useRef(false);

  async function runCheck(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setSession("");
    stopRequested.current = false;
    try {
      const { sessionId } = await api.verifyIdentity({ name, email });
      setSession(sessionId);
      await Promise.all([
        api.startExposureSearch(consent).catch(() => {}),
        api.discoverCandidates(consent),
      ]);
      if (!stopRequested.current) window.location.assign("/candidates");
    } catch (reason) {
      if (!stopRequested.current && !(reason instanceof CheckStoppedError)) {
        setError(
          reason instanceof Error && reason.message === "error"
            ? "error"
            : tr("La découverte de profils n'a pas pu être complétée.", "Profile discovery could not be completed.")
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
          <section>
            <p className="landing-kicker">{tr("REVUE PERSONNELLE / SAISIE", "PERSONAL REVIEW / INPUT")}</p>
            <h1 className="check-title">{tr("Vos données, votre décision.", "Your details, your decision.")}</h1>
            <p className="check-intro">
              {tr(
                "Saisissez votre nom et votre email pour trouver les profils sociaux correspondants, puis confirmez uniquement les comptes que vous contrôlez.",
                "Enter your name and email to find possible matching social profiles, then confirm only accounts you control."
              )}
            </p>
            <form onSubmit={runCheck}>
              <div className="ledger">
                <div className="ledger-row">
                  <span>{tr("01 / NOM COMPLET", "01 / FULL NAME")}</span>
                  <Field><Input autoComplete="name" required value={name} onChange={(_, data) => setName(data.value)} /></Field>
                  <span className="status-stamp">{tr("Requis", "Required")}</span>
                </div>
                <div className="ledger-row">
                  <span>{tr("02 / EMAIL", "02 / EMAIL")}</span>
                  <Field><Input type="email" autoComplete="email" contentBefore={<MailRegular />} required value={email} onChange={(_, data) => setEmail(data.value)} /></Field>
                  <span className="status-stamp">{tr("Requis", "Required")}</span>
                </div>
              </div>
              <Checkbox
                className="consent-check"
                checked={consent}
                onChange={(_, data) => setConsent(data.checked === true)}
                label={tr(
                  "Il s'agit bien de mes coordonnées et j'autorise une recherche ponctuelle de mes propres comptes.",
                  "These are my details, and I authorize a one-time search for my own possible accounts."
                )}
              />
              {error && <MessageBar intent="error" style={{ marginTop: 16 }}>{error}</MessageBar>}
              <Button appearance="primary" type="submit" icon={<SearchRegular />} disabled={!consent || loading} style={{ marginTop: 20 }}>
                {loading ? tr("Démarrage de la recherche...", "Starting account review") : tr("Trouver mes comptes", "Find my accounts")}
              </Button>
              {error && (
                <Button
                  type="button"
                  style={{ marginTop: 12 }}
                  disabled={loading}
                  onClick={async () => {
                    setLoading(true);
                    setError("");
                    try {
                      await api.searchExposure(consent);
                      if (!stopRequested.current) window.location.assign("/results");
                    } catch (reason) {
                      if (!stopRequested.current && !(reason instanceof CheckStoppedError)) {
                        setError(tr("La recherche publique n'a pas pu aboutir.", "The public search could not be completed."));
                      }
                    } finally {
                      setLoading(false);
                    }
                  }}
                >
                  {tr("Continuer avec la recherche publique uniquement", "Continue with public search only")}
                </Button>
              )}
            </form>
            <WorkflowProgress
              key={session}
              enabled={Boolean(session)}
              working={loading}
              onStopRequested={() => { stopRequested.current = true; setError(""); }}
            />
          </section>
          <aside className="summary-panel">
            <Text weight="bold" block style={{ textTransform: "uppercase" }}>
              {tr("Avant de continuer", "Before you continue")}
            </Text>
            <p>
              {tr(
                "Saisissez vos propres informations et ne confirmez que les comptes que vous contrôlez.",
                "Enter your own details and confirm only accounts you control."
              )}
            </p>
          </aside>
        </div>
      </main>
    </AppShell>
  );
}
