"use client";

import { useEffect, useState } from "react";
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

export default function ResultsPage() {
  const [findings, setFindings] = useState<ExposureFinding[]>([]);
  const [agentRuns, setAgentRuns] = useState<PlatformAgentRun[]>([]);
  const [searchDiagnostics, setSearchDiagnostics] = useState<SearchDiagnostics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [exposure, runs, diagnostics] = await Promise.all([
        api.getExposureResults(),
        api.getPlatformRuns(),
        api.getSearchDiagnostics(),
      ]);
      setFindings(exposure);
      setAgentRuns(runs);
      setSearchDiagnostics(diagnostics);
    } catch {
      setError("Results could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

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

  return (
    <AppShell>
      <main>
        <WorkflowProgress enabled showResultsLink={false} onStopped={() => void load()} />
        <p className="landing-kicker">PERSONAL REVIEW / RESULTS</p>
        <Text size={900} weight="semibold" block style={{ fontFamily: "Arial Narrow, Segoe UI", textTransform: "uppercase" }}>Your self-check results</Text>
        {!loading && !error && <p className="results-summary">{exactMatches} exact matches across {findings.length} returned results</p>}
        {error && <MessageBar intent="error" style={{ marginTop: 20 }}>{error}<Button onClick={load}>Retry</Button></MessageBar>}
        {!loading && searchDiagnostics?.status === "failed" && <MessageBar intent="error" style={{ marginTop: 16 }}>
          The public search could not be completed.
        </MessageBar>}
        {!loading && searchDiagnostics?.status === "complete" && findings.length === 0 && <MessageBar intent="info" style={{ marginTop: 16 }}>
          Public search completed successfully and returned no results.
        </MessageBar>}
        {loading ? <ProgressBar style={{ marginTop: 20 }} /> : findings.length === 0 && agentRuns.length === 0 && !error ? (
          <MessageBar intent="info" style={{ marginTop: 20 }}>No public results were returned for this self-check.</MessageBar>
        ) : !error && findings.length ? (
          <Table style={{ marginTop: 20 }}>
            <TableHeader><TableRow><TableHeaderCell>Match</TableHeaderCell><TableHeaderCell>Type</TableHeaderCell><TableHeaderCell>Domain</TableHeaderCell><TableHeaderCell>Result</TableHeaderCell></TableRow></TableHeader>
            <TableBody>{findings.map((item) => <TableRow key={`${item.url}-${item.searched}`}>
              <TableCell><span className="status-stamp">{item.exactMatch ? "Exact" : "Review"}</span></TableCell>
              <TableCell>{item.searchedType}</TableCell>
              <TableCell>{item.domain}</TableCell>
              <TableCell><a href={item.url} target="_blank" rel="noreferrer">{item.title || item.url}</a><p className="result-snippet">{item.snippet}</p></TableCell>
            </TableRow>)}</TableBody>
          </Table>
        ) : null}
        {agentRuns.length > 0 && <section className="agent-results">
          <h2>Account results</h2>
          {agentRuns.map((run, index) => (
            <article className="agent-result" key={`${run.source}-${run.platform}-${index}`}>
              <div className="agent-result-heading">
                <strong>{run.platform}</strong>
                <span className="status-stamp">{runStatuses[run.state]}</span>
              </div>
              {run.profile && <a href={run.profile} target="_blank" rel="noreferrer">View profile</a>}
              {run.facebookProfileAccess && <p>This Facebook profile is {run.facebookProfileAccess}.</p>}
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
                  <Table>
                    <TableHeader><TableRow><TableHeaderCell>Post owner</TableHeaderCell><TableHeaderCell>Post link</TableHeaderCell><TableHeaderCell>Post caption</TableHeaderCell><TableHeaderCell>Interaction</TableHeaderCell></TableRow></TableHeader>
                    <TableBody>{run.linkedinInteractions.map((interaction, index) => (
                      <TableRow key={index}>
                        <TableCell>{interaction.ownerUrl
                          ? <a href={interaction.ownerUrl} target="_blank" rel="noreferrer">{interaction.ownerName || "LinkedIn profile"}</a>
                          : interaction.ownerName || "Unavailable"}</TableCell>
                        <TableCell>{interaction.postUrl && <a href={interaction.postUrl} target="_blank" rel="noreferrer">View post</a>}</TableCell>
                        <TableCell style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{interaction.postCaption}</TableCell>
                        <TableCell>{interaction.commentary}</TableCell>
                      </TableRow>
                    ))}</TableBody>
                  </Table>
                </>
              ) : null}
              {run.linkedinPostComments?.length ? (
                <>
                  <h3>Comments on LinkedIn posts</h3>
                  <Table>
                    <TableHeader><TableRow><TableHeaderCell>Commenter name</TableHeaderCell><TableHeaderCell>Comment</TableHeaderCell><TableHeaderCell>Post</TableHeaderCell></TableRow></TableHeader>
                    <TableBody>{run.linkedinPostComments.map((comment, index) => (
                      <TableRow key={comment.commentUrl ?? index}>
                        <TableCell>{comment.commenterName || "Unavailable"}</TableCell>
                        <TableCell>{comment.text}{comment.commentUrl && <p><a href={comment.commentUrl} target="_blank" rel="noreferrer">View comment</a></p>}</TableCell>
                        <TableCell>{comment.postUrl && <a href={comment.postUrl} target="_blank" rel="noreferrer">View post</a>}</TableCell>
                      </TableRow>
                    ))}</TableBody>
                  </Table>
                </>
              ) : null}
              {run.facebookPreviews?.length ? (
                <>
                  <h3>Facebook mentions</h3>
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
                </>
              ) : null}
            </article>
          ))}
        </section>}
        <div style={{ display: "flex", gap: 12, marginTop: 20 }}>
          <Button appearance="primary" icon={<ArrowLeftRegular />} onClick={() => { window.location.href = "/check"; }}>Run another self-check</Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadResultsJson, "privacyguard-results.json")}>Download all as JSON</Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadWorkbook, "privacyguard-results.xlsx")}>Download all as Excel</Button>
          {agentRuns.some((run) => run.imageCount) && (
            <Button icon={<ArrowDownloadRegular />} onClick={() => void download(api.downloadInstagramImages, "instagram-images.zip")}>
              Download Instagram images
            </Button>
          )}
        </div>
      </main>
    </AppShell>
  );
}
