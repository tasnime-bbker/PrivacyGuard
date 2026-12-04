"use client";

import { useEffect, useState } from "react";
import { Button, Checkbox, MessageBar, ProgressBar, Text } from "@fluentui/react-components";
import { SearchRegular, ShieldCheckmarkRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import type { Candidate } from "../../src/api/types";

export default function CandidatesPage() {
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const result = await api.discoverCandidates(true);
      setCandidates(result.candidates);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Account discovery failed.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function runSelected() {
    setRunning(true);
    setError("");
    try {
      const confirmation = await api.confirmCandidates(selected, confirmed);
      if (confirmation.allowedPlatformIds.length) {
        await api.searchPlatforms(confirmation.allowedPlatformIds);
      }
      try {
        await api.searchExposure(true);
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "Public search failed; agent results are still available.");
      }
      window.location.assign("/results");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The selected agents could not complete.");
    } finally {
      setRunning(false);
    }
  }

  async function runPublicOnly() {
    setRunning(true);
    setError("");
    try {
      await api.searchExposure(true);
      window.location.assign("/results");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The public search could not be completed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <AppShell>
      <main>
        <p className="landing-kicker">PERSONAL REVIEW / ACCOUNT MATCHES</p>
        <Text size={900} weight="semibold" block style={{ fontFamily: "Arial Narrow, Segoe UI", textTransform: "uppercase" }}>Confirm your accounts</Text>
        <p className="check-intro">Review possible matches carefully. Only the profiles you select will be sent to a platform agent.</p>
        <WorkflowProgress enabled />
        <MessageBar intent="warning" style={{ marginBottom: 18 }}>OAuth ownership checks are pending. For this local test, confirm only profiles you control.</MessageBar>
        {error && <MessageBar intent="error" style={{ marginBottom: 16 }}>{error}<Button onClick={load}>Retry discovery</Button></MessageBar>}
        {loading ? <ProgressBar /> : candidates.length ? (
          <div className="ledger">
            {candidates.map((candidate) => (
              <div className="candidate-row" key={candidate.id}>
                <Checkbox
                  checked={selected.includes(candidate.id)}
                  onChange={(_, data) => setSelected((current) => data.checked
                    ? [...current, candidate.id]
                    : current.filter((id) => id !== candidate.id))}
                  aria-label={`Select ${candidate.platform} profile`}
                />
                <div className="candidate-avatar">
                  {candidate.imageUrl
                    ? <img src={candidate.imageUrl} alt="" loading="lazy" />
                    : <span aria-hidden="true">{(candidate.displayName ?? candidate.platform).slice(0, 1).toUpperCase()}</span>}
                </div>
                <div className="candidate-copy">
                  <Text weight="bold" block>{candidate.platform} · {candidate.displayName ?? "Possible account"}</Text>
                  <a href={candidate.profile} target="_blank" rel="noreferrer">{candidate.profile}</a>
                  {candidate.headline && <Text block>{candidate.headline}</Text>}
                </div>
                <span className="status-stamp">{candidate.confidence}% name match</span>
              </div>
            ))}
          </div>
        ) : !error ? <MessageBar intent="info">No supported Facebook or LinkedIn profiles were returned. You can still run the public search for your entered details.</MessageBar> : null}
        <div className="candidate-actions">
          <Checkbox
            checked={confirmed}
            onChange={(_, data) => setConfirmed(data.checked === true)}
            label="I confirm every selected profile belongs to me."
          />
          <div className="action-row">
            <Button appearance="primary" icon={<ShieldCheckmarkRegular />} disabled={!selected.length || !confirmed || loading || running} onClick={() => void runSelected()}>
              {running ? "Running selected agents" : "Check selected accounts"}
            </Button>
            <Button icon={<SearchRegular />} disabled={loading || running} onClick={() => void runPublicOnly()}>
              Public search only
            </Button>
          </div>
        </div>
      </main>
    </AppShell>
  );
}
