"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Checkbox, Field, Input, MessageBar, Text } from "@fluentui/react-components";
import { MailRegular, SearchRegular } from "@fluentui/react-icons";
import { AppShell, useAccountStatus } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import { CheckStoppedError } from "../../src/api/client";

export default function SelfCheckPage() {
  return <AppShell requireSignIn><SelfCheck /></AppShell>;
}

function SelfCheck() {
  const account = useAccountStatus();
  const [name, setName] = useState("");
  const [email, setEmail] = useState(account?.email ?? "");
  const isVerifiedEmail = account?.verified && email.trim().toLowerCase() === account.email?.toLowerCase();
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [session, setSession] = useState("");
  const [cloudArchive, setCloudArchive] = useState(false);
  const [archiveAvailable, setArchiveAvailable] = useState(false);
  const [variants, setVariants] = useState<string[]>([]);
  const stopRequested = useRef(false);

  useEffect(() => {
    fetch("/api/health").then((response) => response.json()).then((health) => {
      setArchiveAvailable(health.services?.archive === "supabase");
    }).catch(() => {});
  }, []);

  async function runCheck(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setSession("");
    stopRequested.current = false;
    try {
      const { sessionId } = await api.verifyIdentity({ name, email });
      setSession(sessionId);
      if (archiveAvailable) {
        const response = await fetch(`/api/session/${encodeURIComponent(sessionId)}/consent`, {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ cloud_archive: cloudArchive }),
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
        setError(reason instanceof Error && reason.message ? reason.message : "Profile discovery could not be completed.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <main>
        <div className="page-grid">
          <section>
            <p className="landing-kicker">PERSONAL REVIEW / INPUT</p>
            <h1 className="check-title">Your details, your decision.</h1>
            <p className="check-intro">Enter your name and email to find possible matching social profiles, then confirm only accounts you control.</p>
            <form onSubmit={runCheck}>
              <div className="ledger">
                <div className="ledger-row"><span>01 / FULL NAME</span><Field><Input aria-label="Full name" autoComplete="name" required value={name} onChange={(_, data) => setName(data.value)} /></Field><span className="status-stamp">Required</span></div>
                <div className="ledger-row">
                  <span>02 / EMAIL</span>
                  <Field>
                    <Input aria-label="Email address" type="email" autoComplete="email" contentBefore={<MailRegular />}
                      required value={email} onChange={(_, data) => setEmail(data.value)} />
                  </Field>
                  <span className="status-stamp">{isVerifiedEmail ? "Verified" : "Required"}</span>
                </div>
              </div>
              <Button type="button" disabled={name.trim().length < 2} onClick={async () => {
                const response = await fetch("/api/name-variants", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) });
                if (response.ok) setVariants((await response.json()).variants.filter((variant: string) => variant !== name));
              }}>Suggest alternate spellings</Button>
              {variants.map((variant) => <Button key={variant} type="button" onClick={() => { setName(variant); setVariants([]); }}>{variant}</Button>)}
              <Checkbox
                className="consent-check"
                checked={consent}
                onChange={(_, data) => setConsent(data.checked === true)}
                label="These are my details, and I authorize a one-time search for my own possible accounts."
              />
              {archiveAvailable && <Checkbox className="consent-check" checked={cloudArchive}
                onChange={(_, data) => setCloudArchive(data.checked === true)} label="Save a private copy of this scan in my account." />}
              {error && <MessageBar intent="error" style={{ marginTop: 16 }}>{error}</MessageBar>}
              <Button appearance="primary" type="submit" icon={<SearchRegular />} disabled={!consent || loading} style={{ marginTop: 20 }}>
                {loading ? "Starting account review" : "Find my accounts"}
              </Button>
              {error && session && <Button type="button" style={{ marginTop: 12 }} disabled={loading} onClick={async () => {
                setLoading(true);
                setError("");
                try {
                  await api.searchExposure(consent);
                  if (!stopRequested.current) window.location.assign("/results");
                } catch (reason) {
                  if (!stopRequested.current && !(reason instanceof CheckStoppedError)) setError("The public search could not be completed.");
                } finally {
                  setLoading(false);
                }
              }}>Continue with public search only</Button>}
            </form>
            <WorkflowProgress key={session} enabled={Boolean(session)} working={loading}
              onStopRequested={() => { stopRequested.current = true; setError(""); }} />
          </section>
          <aside className="summary-panel">
            <Text weight="bold" block style={{ textTransform: "uppercase" }}>Before you continue</Text>
            <p>Enter your own details and confirm only accounts you control.</p>
          </aside>
        </div>
    </main>
  );
}
