"use client";

import { useState } from "react";
import { Button, Checkbox, Field, Input, MessageBar, ProgressBar, Text } from "@fluentui/react-components";
import { MailRegular, SearchRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";

export default function SelfCheckPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [progressEnabled, setProgressEnabled] = useState(false);

  async function runCheck(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      await api.verifyIdentity({ name, email, phone });
      setProgressEnabled(true);
      try {
        await api.startExposureSearch(consent);
      } catch {
        setError("Public search could not start. Account discovery will continue.");
      }
      await api.discoverCandidates(consent);
      window.location.assign("/candidates");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The self-check could not be completed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell>
      <main>
        <div className="page-grid">
          <section>
            <p className="landing-kicker">PERSONAL REVIEW / INPUT</p>
            <h1 className="check-title">Your details, your decision.</h1>
            <p className="check-intro">Enter one set of contact details to find possible matching social profiles, then confirm only accounts you control.</p>
            <form onSubmit={runCheck}>
              <div className="ledger">
                <div className="ledger-row"><span>01 / FULL NAME</span><Field><Input autoComplete="name" required value={name} onChange={(_, data) => setName(data.value)} /></Field><span className="status-stamp">Required</span></div>
                <div className="ledger-row"><span>02 / EMAIL</span><Field><Input type="email" autoComplete="email" contentBefore={<MailRegular />} required value={email} onChange={(_, data) => setEmail(data.value)} /></Field><span className="status-stamp">Required</span></div>
                <div className="ledger-row"><span>03 / PHONE</span><Field><Input type="tel" autoComplete="tel" required value={phone} onChange={(_, data) => setPhone(data.value)} /></Field><span className="status-stamp">Required</span></div>
              </div>
              <Checkbox
                className="consent-check"
                checked={consent}
                onChange={(_, data) => setConsent(data.checked === true)}
                label="These are my details, and I authorize a one-time search for my own possible accounts."
              />
              {error && <MessageBar intent="error" style={{ marginTop: 16 }}>{error}</MessageBar>}
              {loading && <ProgressBar style={{ marginTop: 16 }} />}
              <Button appearance="primary" type="submit" icon={<SearchRegular />} disabled={!consent || loading} style={{ marginTop: 20 }}>
                {loading ? "Starting account review" : "Find my accounts"}
              </Button>
              {error && <Button type="button" style={{ marginTop: 12 }} disabled={loading} onClick={async () => {
                setLoading(true);
                setError("");
                try {
                  setProgressEnabled(true);
                  await api.searchExposure(consent);
                  window.location.assign("/results");
                } catch (reason) {
                  setError(reason instanceof Error ? reason.message : "The public search could not be completed.");
                } finally {
                  setLoading(false);
                }
              }}>Continue with public search only</Button>}
            </form>
            <WorkflowProgress enabled={progressEnabled} />
          </section>
          <aside className="summary-panel">
            <Text weight="bold" block style={{ textTransform: "uppercase" }}>Before you continue</Text>
            <p>This local prototype uses your consent declaration. It does not authenticate your email or prove account ownership.</p>
            <p>OAuth verification is deferred until provider developer apps are configured.</p>
            <p>OAuth is not configured in this local build. Account choices are self-attested and scripts run only for profiles you select.</p>
          </aside>
        </div>
      </main>
    </AppShell>
  );
}