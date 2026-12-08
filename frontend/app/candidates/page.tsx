"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Checkbox, MessageBar, Text } from "@fluentui/react-components";
import { SearchRegular, ShieldCheckmarkRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import { CheckStoppedError } from "../../src/api/client";
import type { Candidate } from "../../src/api/types";

export default function CandidatesPage() {
  return <AppShell requireSignIn><Candidates /></AppShell>;
}

function Candidates() {
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [scraperPlatforms, setScraperPlatforms] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [incomplete, setIncomplete] = useState(false);
  const [stopRequested, setStopRequested] = useState(false);
  const stopRequestedRef = useRef(false);

  function markStopRequested() {
    stopRequestedRef.current = true;
    setStopRequested(true);
    setError("");
  }

  async function load(retry = false) {
    setLoading(true);
    setError("");
    try {
      const result = await api.discoverCandidates(true, retry);
      setCandidates(result.candidates);
      setScraperPlatforms(result.scraperPlatformIds);
      setIncomplete(result.incomplete);
      if (retry) {
        setSelected([]);
        setConfirmed(false);
      }
    } catch (reason) {
      if (reason instanceof CheckStoppedError) markStopRequested();
      else if (!stopRequestedRef.current) setError(reason instanceof Error && reason.message ? reason.message : "Profile discovery could not be completed.");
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
      if (stopRequestedRef.current) return;
      const publicSearch = api.searchExposure(true).catch(() => {});
      if (confirmation.allowedPlatformIds.length) {
        await Promise.all([api.searchPlatforms(confirmation.allowedPlatformIds), publicSearch]);
      } else {
        await publicSearch;
      }
      if (!stopRequestedRef.current) window.location.assign("/results");
    } catch (reason) {
      if (reason instanceof CheckStoppedError) markStopRequested();
      else if (!stopRequestedRef.current) setError("The selected account checks could not be completed.");
    } finally {
      setRunning(false);
    }
  }

  async function runPublicOnly() {
    setRunning(true);
    setError("");
    try {
      await api.searchExposure(true);
      if (!stopRequestedRef.current) window.location.assign("/results");
    } catch (reason) {
      if (reason instanceof CheckStoppedError) markStopRequested();
      else if (!stopRequestedRef.current) setError("The public search could not be completed.");
    } finally {
      setRunning(false);
    }
  }

  const groups = new Map<string, Candidate[]>();
  for (const candidate of candidates) {
    const group = groups.get(candidate.platform);
    if (group) group.push(candidate);
    else groups.set(candidate.platform, [candidate]);
  }
  const hasScraperSelection = candidates.some(
    (candidate) => selected.includes(candidate.id) && scraperPlatforms.includes(candidate.platform),
  );

  return (
    <main>
        <p className="landing-kicker">PERSONAL REVIEW / ACCOUNT MATCHES</p>
        <Text size={900} weight="semibold" block style={{ fontFamily: "Arial Narrow, Segoe UI", textTransform: "uppercase" }}>Confirm your accounts</Text>
        <p className="check-intro">Review possible matches and confirm your profiles. You can check activity on Facebook, Instagram, and LinkedIn.</p>
        <WorkflowProgress enabled working={loading || running} onStopRequested={markStopRequested}
          scrollIntoView={running} startingMessage={running ? "Preparing your account checks." : "Finding possible social profiles."} />
        {error && <MessageBar intent="error" style={{ marginBottom: 16 }}>{error}<Button onClick={() => void load(true)}>Retry discovery</Button></MessageBar>}
        {!error && incomplete && !loading && !stopRequested && <MessageBar intent="warning" style={{ marginBottom: 16 }}>
          Some platforms took too long to respond. <Button disabled={running} onClick={() => void load(true)}>Retry discovery</Button>
        </MessageBar>}
        {loading ? null : candidates.length ? (
          [...groups].sort(([left], [right]) => left.localeCompare(right)).map(([platform, profiles]) => (
            <section className="candidate-platform" key={platform} aria-label={platform}>
              <div className="candidate-platform-heading">
                <h2>{platform}</h2>
                {!scraperPlatforms.includes(platform) && <span className="status-stamp">Profile match</span>}
              </div>
              <div className="ledger">
                {profiles.map((candidate) => (
                  <div className="candidate-row" key={candidate.id}>
                    <Checkbox
                      checked={selected.includes(candidate.id)}
                      onChange={(_, data) => setSelected((current) => data.checked
                        ? [...current, candidate.id]
                        : current.filter((id) => id !== candidate.id))}
                      aria-label={`Select ${candidate.displayName ?? "profile"} on ${platform}`}
                    />
                    <div className="candidate-avatar">
                      <span aria-hidden="true">{(candidate.displayName ?? platform).slice(0, 1).toUpperCase()}</span>
                      {(candidate.avatarDataUrl || candidate.imageUrl) && (
                        <img src={candidate.avatarDataUrl ?? candidate.imageUrl} alt="" loading="lazy" referrerPolicy="no-referrer"
                          onError={({ currentTarget }) => {
                            if (candidate.imageUrl && currentTarget.src !== candidate.imageUrl) {
                              currentTarget.src = candidate.imageUrl;
                            } else {
                              currentTarget.hidden = true;
                            }
                          }} />
                      )}
                    </div>
                    <div className="candidate-copy">
                      <Text weight="bold" block>{candidate.displayName ?? "Possible account"}</Text>
                      <a href={candidate.profile} target="_blank" rel="noreferrer">{candidate.profile}</a>
                      {candidate.headline && <Text block>{candidate.headline}</Text>}
                    </div>
                    <span className="status-stamp">{candidate.confidence}% name match</span>
                  </div>
                ))}
              </div>
            </section>
          ))
        ) : !error && !incomplete && !stopRequested ? <MessageBar intent="info">No matching social profiles were found. You can still run the public search.</MessageBar> : null}
        <div className="candidate-actions">
          <Checkbox
            checked={confirmed}
            onChange={(_, data) => setConfirmed(data.checked === true)}
            label="I confirm every selected profile belongs to me."
          />
          <div className="action-row">
            <Button appearance="primary" icon={<ShieldCheckmarkRegular />} disabled={!selected.length || !confirmed || loading || running || stopRequested} onClick={() => void runSelected()}>
              {running ? "Preparing results" : hasScraperSelection ? "Check selected accounts" : "Save selected profiles"}
            </Button>
            <Button icon={<SearchRegular />} disabled={loading || running || stopRequested} onClick={() => void runPublicOnly()}>
              Public search only
            </Button>
          </div>
        </div>
    </main>
  );
}
