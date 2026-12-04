"use client";

import { useEffect, useState } from "react";
import { Button, MessageBar, ProgressBar, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from "@fluentui/react-components";
import { ArrowDownloadRegular, ArrowLeftRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import type { ExposureFinding, PlatformAgentRun, SearchDiagnostics } from "../../src/api/types";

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
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Results could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function download() {
    setError("");
    try {
      const blob = await api.downloadWorkbook();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "privacyguard-results.xlsx";
      link.click();
      URL.revokeObjectURL(link.href);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Workbook download failed.");
    }
  }

  const exactMatches = findings.filter((finding) => finding.exactMatch).length;

  return (
    <AppShell>
      <main>
        <WorkflowProgress enabled />
        <p className="landing-kicker">PERSONAL REVIEW / RESULTS</p>
        <Text size={900} weight="semibold" block style={{ fontFamily: "Arial Narrow, Segoe UI", textTransform: "uppercase" }}>Your public search results</Text>
        {!loading && !error && <p className="results-summary">{exactMatches} exact matches across {findings.length} returned results</p>}
        {error && <MessageBar intent="error" style={{ marginTop: 20 }}>{error}<Button onClick={load}>Retry</Button></MessageBar>}
        {!loading && searchDiagnostics?.status === "failed" && <MessageBar intent="error" style={{ marginTop: 16 }}>
          Public search failed: {searchDiagnostics.error ?? "The provider request did not complete."}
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
        {searchDiagnostics?.queries.length ? <section className="agent-results">
          <h2>Public search queries</h2>
          <Table>
            <TableHeader><TableRow><TableHeaderCell>Identifier</TableHeaderCell><TableHeaderCell>Status</TableHeaderCell><TableHeaderCell>Results</TableHeaderCell><TableHeaderCell>Activity</TableHeaderCell></TableRow></TableHeader>
            <TableBody>{searchDiagnostics.queries.map((query, index) => <TableRow key={`${query.type}-${index}`}>
              <TableCell>{query.type}</TableCell>
              <TableCell><span className="status-stamp">{query.state}</span></TableCell>
              <TableCell>{query.resultCount ?? "-"}</TableCell>
              <TableCell>{query.message}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </section> : null}
        {agentRuns.length > 0 && <section className="agent-results">
          <h2>Platform agent runs</h2>
          {agentRuns.map((run, index) => (
            <article className="agent-result" key={`${run.source}-${run.platform}-${index}`}>
              <div className="agent-result-heading">
                <strong>{run.platform} / {run.source}</strong>
                <span className="status-stamp">{run.state.replaceAll("_", " ")}</span>
              </div>
              {run.message && <p>{run.message}</p>}
              {run.profile && <a href={run.profile} target="_blank" rel="noreferrer">{run.profile}</a>}
              {run.recordCount !== undefined && <p>{run.recordCount} record(s) returned</p>}
              {run.outputFile && <p className="results-summary">Saved locally: {run.outputFile}</p>}
              {run.records?.length ? <pre className="agent-output">{JSON.stringify(run.records.slice(0, 3), null, 2)}</pre> : null}
              {run.profileData && <pre className="agent-output">{JSON.stringify(run.profileData, null, 2)}</pre>}
            </article>
          ))}
        </section>}
        <div style={{ display: "flex", gap: 12, marginTop: 20 }}>
          <Button appearance="primary" icon={<ArrowLeftRegular />} onClick={() => { window.location.href = "/check"; }}>Run another self-check</Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download()}>Download all as Excel</Button>
        </div>
      </main>
    </AppShell>
  );
}
