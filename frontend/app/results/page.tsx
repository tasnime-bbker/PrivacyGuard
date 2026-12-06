"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Button, MessageBar, ProgressBar, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from "@fluentui/react-components";
import { ArrowDownloadRegular, ArrowLeftRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import type { ExposureFinding, PlatformAgentRun, SearchDiagnostics } from "../../src/api/types";

const runStatuses: Record<PlatformAgentRun["state"], string> = {
  complete: "Complete",
  partial: "Partial results",
  missing_config: "Unavailable",
  failed: "Unavailable",
  rejected: "Account unavailable",
  unsupported: "Unavailable",
};

const queryLabels: Record<string, string> = { name: "Name", email: "Email", phone: "Phone" };

function profileDetails(run: PlatformAgentRun) {
  const fields = run.platform === "LinkedIn"
    ? [["Name", "fullName"], ["Headline", "headline"], ["Company", "companyName"], ["Location", "addressWithCountry"], ["About", "about"]]
    : run.platform === "Instagram"
      ? [["Name", "name"], ["Username", "username"], ["Bio", "bio"], ["Category", "category"], ["Followers", "followers"],
         ["Following", "following"], ["Posts", "post_count"]]
      : [["Name", "name"], ["About", "about"], ["Work and education", "about_work_and_education"], ["Places", "about_places"]];
  const records = run.platform === "LinkedIn" ? run.records ?? [] : [run.profileData];
  return records.flatMap((item, index) => {
    if (!item || typeof item !== "object" || Array.isArray(item)) return [];
    const values = item as Record<string, unknown>;
    const details = fields.flatMap(([label, key]) => {
      const value = values[key];
      return typeof value === "number" || (typeof value === "string" && value.trim())
        ? [<p key={key}><strong>{label}</strong> {value}</p>] : [];
    });
    return details.length ? [<div key={index} aria-label={run.platform + " profile"}>{details}</div>] : [];
  });
}

const ROWS_PER_BATCH = 25;

function ResultsTable<T>({ heading, items, renderRow }: {
  heading: ReactNode;
  items: T[];
  renderRow: (item: T, index: number) => ReactNode;
}) {
  const [visible, setVisible] = useState(ROWS_PER_BATCH);
  const remaining = items.length - visible;
  return <>
    <Table>{heading}<TableBody>{items.slice(0, visible).map(renderRow)}</TableBody></Table>
    {remaining > 0 && <Button style={{ marginTop: 8 }} onClick={() => setVisible(visible + ROWS_PER_BATCH)}>
      Show {Math.min(remaining, ROWS_PER_BATCH)} more ({visible} of {items.length} shown)
    </Button>}
  </>;
}

function FacebookSearchSummary({ run }: { run: PlatformAgentRun }) {
  const previews = run.facebookPreviews ?? [];
  const matching = previews.filter((preview) => preview.nameInPreview || preview.tagged).length;
  const coverage = run.facebookSearch;
  return <>
    {coverage?.pagesSearched !== undefined && <p><strong>Google pages fetched</strong> {coverage.pagesSearched}</p>}
    <p>{previews.length} Facebook links saved. {matching} show the name or tag in the Google preview.</p>
    {coverage?.resultsSeen !== undefined && (
      <p>Google returned {coverage.resultsSeen} search results.</p>
    )}
    {(coverage?.state === "partial" || coverage?.state === "failed") && coverage.message && <p>{coverage.message}</p>}
  </>;
}

export default function ResultsPage() {
  const [findings, setFindings] = useState<ExposureFinding[]>([]);
  const [agentRuns, setAgentRuns] = useState<PlatformAgentRun[]>([]);
  const [searchDiagnostics, setSearchDiagnostics] = useState<SearchDiagnostics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [verifiedEmail, setVerifiedEmail] = useState(false);
  const [emailChecks, setEmailChecks] = useState<{ provider: string; status: string; items: unknown[] }[]>([]);
  const [inventory, setInventory] = useState<{ platform: string; profile: string; priority: string; procedure: { help_url: string | null; steps: string[] } }[]>([]);

  const load = useCallback(async (showProgress = true) => {
    if (showProgress) setLoading(true);
    setError("");
    try {
      const { findings, agentRuns, diagnostics } = await api.getResultsPage();
      setFindings(findings);
      setAgentRuns(agentRuns);
      setSearchDiagnostics(diagnostics);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Results could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (searchDiagnostics?.status !== "running" || error) return;
    const timer = window.setTimeout(() => void load(false), 1500);
    return () => window.clearTimeout(timer);
  }, [searchDiagnostics, error, load]);
  useEffect(() => {
    fetch("/api/auth/status").then((response) => response.json()).then((status) => setVerifiedEmail(status.verified === true)).catch(() => {});
  }, []);

  async function download(getFile: () => Promise<Blob>, filename: string) {
    setError("");
    try {
      const blob = await getFile();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = filename;
      link.click();
      URL.revokeObjectURL(link.href);
    } catch {
      setError("The file could not be downloaded.");
    }
  }

  const exactMatches = findings.filter((finding) => finding.exactMatch).length;
  const facebookIssues = agentRuns.filter((run) => run.platform === "Facebook" && run.state !== "complete" && run.message);

  return (
    <AppShell>
      <main>
        <p className="landing-kicker">PERSONAL REVIEW / RESULTS</p>
        <Text size={900} weight="semibold" block style={{ fontFamily: "Arial Narrow, Segoe UI", textTransform: "uppercase" }}>Your self-check results</Text>
        {error && <MessageBar intent="error" style={{ marginTop: 20 }}>{error}<Button onClick={() => void load()}>Retry</Button></MessageBar>}
        {facebookIssues.map((run, index) => <MessageBar key={index} intent="warning" style={{ marginTop: 16 }}>
          <strong>Facebook profile scan</strong> {run.message}
        </MessageBar>)}
        <WorkflowProgress enabled showResultsLink={false} showFailureDetails={false} onStopped={() => void load()} />
        <section aria-labelledby="public-search-heading">
          <h2 id="public-search-heading">Public Search</h2>
          {loading && <ProgressBar />}
          {searchDiagnostics?.status === "failed" && <MessageBar intent="error">
            {searchDiagnostics.error || "The public search could not be completed."}
          </MessageBar>}
          {searchDiagnostics?.status === "running" && <p role="status">Public Search is still running.</p>}
          {searchDiagnostics?.status === "stopped" && <p>Public Search was stopped.</p>}
          {searchDiagnostics?.status === "not_started" && <p>Public Search has not started.</p>}
          {searchDiagnostics && searchDiagnostics.queries.length > 0 && <ul className="search-query-summary" aria-label="Public Search outcomes">
            {searchDiagnostics.queries.map((query, index) => (
              <li key={index}>
                <strong>{queryLabels[query.type] ?? query.type}</strong>{" "}
                {query.state === "complete" && query.resultCount !== undefined
                  ? `${query.resultCount} ${query.resultCount === 1 ? "result" : "results"}`
                  : query.state === "failed" ? "Failed" : query.state === "running" ? "Searching…" : query.state}
                {query.state === "failed" && query.message && query.message !== searchDiagnostics.error && <p>{query.message}</p>}
              </li>
            ))}
          </ul>}
          {!loading && searchDiagnostics?.status === "complete" && <p className="results-summary">
            {exactMatches} exact matches across {findings.length} returned results
          </p>}
          {findings.length > 0 && (
          <Table style={{ marginTop: 20 }}>
            <TableHeader><TableRow><TableHeaderCell>Match</TableHeaderCell><TableHeaderCell>Type</TableHeaderCell><TableHeaderCell>Domain</TableHeaderCell><TableHeaderCell>Result</TableHeaderCell></TableRow></TableHeader>
            <TableBody>{findings.map((item) => <TableRow key={`${item.url}-${item.searched}`}>
              <TableCell><span className="status-stamp">{item.exactMatch ? "Exact" : "Review"}</span></TableCell>
              <TableCell>{item.searchedType}</TableCell>
              <TableCell>{item.domain}</TableCell>
              <TableCell><a href={item.url} target="_blank" rel="noreferrer">{item.title || item.url}</a><p className="result-snippet">{item.snippet}</p></TableCell>
            </TableRow>)}</TableBody>
          </Table>
          )}
        </section>
        {agentRuns.length > 0 && <section className="agent-results">
          <h2>Account results</h2>
          {agentRuns.map((run, index) => (
            <article className="agent-result" key={`${run.source}-${run.platform}-${index}`}>
              <div className="agent-result-heading">
                <strong>{run.platform}</strong>
                <span className="status-stamp">{runStatuses[run.state]}</span>
              </div>
              {run.profile && <a href={run.profile} target="_blank" rel="noreferrer">View profile</a>}
              {run.platform === "Instagram" && run.message && <p>{run.message}</p>}
              {run.recordCount !== undefined && <p>{run.recordCount} items found</p>}
              {profileDetails(run)}
              {run.platform === "LinkedIn" && !run.records?.length && <p>LinkedIn profile details are unavailable.</p>}
              {run.instagramPosts?.length ? (
                <>
                  <h3>Instagram posts</h3>
                  <Table>
                    <TableHeader><TableRow><TableHeaderCell>Post</TableHeaderCell><TableHeaderCell>Date</TableHeaderCell><TableHeaderCell>Caption</TableHeaderCell></TableRow></TableHeader>
                    <TableBody>{run.instagramPosts.map((post) => (
                      <TableRow key={post.url}>
                        <TableCell><a href={post.url} target="_blank" rel="noreferrer">{post.kind || "View post"}</a></TableCell>
                        <TableCell>{post.date?.slice(0, 10)}</TableCell>
                        <TableCell style={{ whiteSpace: "pre-wrap" }}>{post.caption}</TableCell>
                      </TableRow>
                    ))}</TableBody>
                  </Table>
                </>
              ) : null}
              {run.linkedinInteractions?.length ? (
                <>
                  <h3>LinkedIn interactions</h3>
                  <ResultsTable items={run.linkedinInteractions}
                    heading={<TableHeader><TableRow><TableHeaderCell>Post owner</TableHeaderCell><TableHeaderCell>Post link</TableHeaderCell><TableHeaderCell>Post caption</TableHeaderCell><TableHeaderCell>Interaction</TableHeaderCell></TableRow></TableHeader>}
                    renderRow={(interaction, index) => (
                      <TableRow key={index}>
                        <TableCell>{interaction.ownerUrl
                          ? <a href={interaction.ownerUrl} target="_blank" rel="noreferrer">{interaction.ownerName || "LinkedIn profile"}</a>
                          : interaction.ownerName || "Unavailable"}</TableCell>
                        <TableCell>{interaction.postUrl && <a href={interaction.postUrl} target="_blank" rel="noreferrer">View post</a>}</TableCell>
                        <TableCell style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{interaction.postCaption}</TableCell>
                        <TableCell>{interaction.commentary}</TableCell>
                      </TableRow>
                    )} />
                </>
              ) : null}
              {run.linkedinPostComments?.length ? (
                <>
                  <h3>Comments on LinkedIn posts</h3>
                  <ResultsTable items={run.linkedinPostComments}
                    heading={<TableHeader><TableRow><TableHeaderCell>Commenter name</TableHeaderCell><TableHeaderCell>Comment</TableHeaderCell><TableHeaderCell>Post</TableHeaderCell></TableRow></TableHeader>}
                    renderRow={(comment, index) => (
                      <TableRow key={comment.commentUrl ?? index}>
                        <TableCell>{comment.commenterName || "Unavailable"}</TableCell>
                        <TableCell>{comment.text}{comment.commentUrl && <p><a href={comment.commentUrl} target="_blank" rel="noreferrer">View comment</a></p>}</TableCell>
                        <TableCell>{comment.postUrl && <a href={comment.postUrl} target="_blank" rel="noreferrer">View post</a>}</TableCell>
                      </TableRow>
                    )} />
                </>
              ) : null}
              {run.facebookPreviews && (
                <>
                  <h3>Facebook previews from Google</h3>
                  <FacebookSearchSummary run={run} />
                  {run.facebookPreviews.length > 0 && (
                  <Table>
                    <TableHeader><TableRow><TableHeaderCell>Result type</TableHeaderCell><TableHeaderCell>Group or page name</TableHeaderCell><TableHeaderCell>Match</TableHeaderCell><TableHeaderCell>Result</TableHeaderCell></TableRow></TableHeader>
                    <TableBody>{run.facebookPreviews.map((preview) => (
                      <TableRow key={preview.url}>
                        <TableCell>{preview.kind}</TableCell>
                        <TableCell>{preview.groupOrPageName}</TableCell>
                        <TableCell>{preview.nameInPreview ? "Name found" : preview.tagged ? "Tag found" : "Review"}</TableCell>
                        <TableCell>
                          <a href={preview.url} target="_blank" rel="noreferrer">{preview.title || preview.url}</a>
                          {preview.snippet && <p className="result-snippet">{preview.snippet}</p>}
                        </TableCell>
                      </TableRow>
                    ))}</TableBody>
                  </Table>
                  )}
                </>
              )}
            </article>
          ))}
        </section>}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 20 }}>
          <Button appearance="primary" icon={<ArrowLeftRegular />} onClick={() => { window.location.href = "/check"; }}>Run another self-check</Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadResultsJson, "privacyguard-results.json")}>Download all as JSON</Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadWorkbook, "privacyguard-results.xlsx")}>Download all as Excel</Button>
          <Button disabled={loading} onClick={async () => {
            const sessionId = window.sessionStorage.getItem("privacyGuardSession");
            if (!sessionId || !window.confirm("Delete this scan from your account? Local result files will remain on this device.")) return;
            try {
              await api.deleteSession(sessionId);
              window.location.assign("/check");
            } catch {
              setError("Your scan could not be deleted. Try again.");
            }
          }}>Delete my data now</Button>
          <Button disabled={loading} onClick={async () => {
            const sessionId = window.sessionStorage.getItem("privacyGuardSession");
            if (!sessionId) return;
            try {
              const response = await fetch(`/api/results/${encodeURIComponent(sessionId)}/inventory`);
              if (!response.ok) throw new Error();
              setInventory((await response.json()).accounts);
            } catch { setError("The account inventory could not be loaded."); }
          }}>Account inventory and removal steps</Button>
          {verifiedEmail && <Button disabled={loading} onClick={async () => {
            const sessionId = window.sessionStorage.getItem("privacyGuardSession");
            if (!sessionId || !window.confirm("Check your verified email with XposedOrNot and check its hash with Gravatar?")) return;
            try {
              const path = `/api/session/${encodeURIComponent(sessionId)}`;
              const consent = await fetch(`${path}/consent`, { method: "PUT", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email_checks: true }) });
              if (!consent.ok) throw new Error();
              const response = await fetch(`${path}/email-checks`, { method: "POST" });
              if (!response.ok) throw new Error();
              setEmailChecks((await response.json()).email_checks);
            } catch { setError("The verified email checks could not be completed."); }
          }}>Check my verified email</Button>}
          {agentRuns.some((run) => run.imageCount) && (
            <Button icon={<ArrowDownloadRegular />} onClick={() => void download(api.downloadInstagramImages, "instagram-images.zip")}>
              Download Instagram images
            </Button>
          )}
        </div>
        {inventory.map((account) => <section className="ledger" key={account.profile}>
          <h2>{account.platform} · {account.priority}</h2>
          <ol>{account.procedure.steps.map((step) => <li key={step}>{step}</li>)}</ol>
          {account.procedure.help_url && <a href={account.procedure.help_url} target="_blank" rel="noreferrer">Platform instructions</a>}
        </section>)}
        {emailChecks.map((check) => <section className="ledger" key={check.provider}>
          <h2>{check.provider}</h2><p>{check.status.replaceAll("_", " ")}</p>
          {check.items.map((item, index) => <p key={index}>{typeof item === "string" ? item : JSON.stringify(item)}</p>)}
        </section>)}
      </main>
    </AppShell>
  );
}
