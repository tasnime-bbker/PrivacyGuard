"use client";

import { useEffect, useState } from "react";
import { Button, MessageBar, ProgressBar, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from "@fluentui/react-components";
import { ArrowDownloadRegular, ArrowLeftRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import type { ExposureFinding, PlatformAgentRun, SearchDiagnostics } from "../../src/api/types";
import { useI18n } from "@/lib/i18n";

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
  const { tr } = useI18n();
  const [findings, setFindings] = useState<ExposureFinding[]>([]);
  const [agentRuns, setAgentRuns] = useState<PlatformAgentRun[]>([]);
  const [searchDiagnostics, setSearchDiagnostics] = useState<SearchDiagnostics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const runStatuses: Record<PlatformAgentRun["state"], string> = {
    complete: tr("Terminé", "Complete"),
    partial: tr("Résultats partiels", "Partial results"),
    missing_config: tr("Indisponible", "Unavailable"),
    failed: tr("Indisponible", "Unavailable"),
    rejected: tr("Compte indisponible", "Account unavailable"),
    unsupported: tr("Indisponible", "Unavailable"),
  };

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
      setError(tr("Les résultats n'ont pas pu être chargés.", "Results could not be loaded."));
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
      setError(tr("Le fichier n'a pas pu être téléchargé.", "The file could not be downloaded."));
    }
  }

  const exactMatches = findings.filter((finding) => finding.exactMatch).length;

  return (
    <AppShell>
      <main>
        <WorkflowProgress enabled showResultsLink={false} onStopped={() => void load()} />
        <p className="landing-kicker">{tr("REVUE PERSONNELLE / RÉSULTATS", "PERSONAL REVIEW / RESULTS")}</p>
        <Text size={900} weight="semibold" block style={{ fontFamily: "Arial Narrow, Segoe UI", textTransform: "uppercase" }}>
          {tr("Vos résultats d'auto-vérification", "Your self-check results")}
        </Text>
        {!loading && !error && (
          <p className="results-summary">
            {tr(
              `${exactMatches} correspondance(s) exacte(s) sur ${findings.length} résultat(s)`,
              `${exactMatches} exact matches across ${findings.length} returned results`
            )}
          </p>
        )}
        {error && (
          <MessageBar intent="error" style={{ marginTop: 20 }}>
            {error}<Button onClick={load}>{tr("Réessayer", "Retry")}</Button>
          </MessageBar>
        )}
        {!loading && searchDiagnostics?.status === "failed" && (
          <MessageBar intent="error" style={{ marginTop: 16 }}>
            {tr("La recherche publique n'a pas pu aboutir.", "The public search could not be completed.")}
          </MessageBar>
        )}
        {!loading && searchDiagnostics?.status === "complete" && findings.length === 0 && (
          <MessageBar intent="info" style={{ marginTop: 16 }}>
            {tr("Recherche publique terminée sans résultat.", "Public search completed successfully and returned no results.")}
          </MessageBar>
        )}
        {loading ? <ProgressBar style={{ marginTop: 20 }} /> : findings.length === 0 && agentRuns.length === 0 && !error ? (
          <MessageBar intent="info" style={{ marginTop: 20 }}>
            {tr("Aucun résultat public retourné pour cette vérification.", "No public results were returned for this self-check.")}
          </MessageBar>
        ) : !error && findings.length ? (
          <Table style={{ marginTop: 20 }}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{tr("Correspondance", "Match")}</TableHeaderCell>
                <TableHeaderCell>{tr("Type", "Type")}</TableHeaderCell>
                <TableHeaderCell>{tr("Domaine", "Domain")}</TableHeaderCell>
                <TableHeaderCell>{tr("Résultat", "Result")}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {findings.map((item) => (
                <TableRow key={`${item.url}-${item.searched}`}>
                  <TableCell><span className="status-stamp">{item.exactMatch ? tr("Exact", "Exact") : tr("À revoir", "Review")}</span></TableCell>
                  <TableCell>{item.searchedType}</TableCell>
                  <TableCell>{item.domain}</TableCell>
                  <TableCell>
                    <a href={item.url} target="_blank" rel="noreferrer">{item.title || item.url}</a>
                    <p className="result-snippet">{item.snippet}</p>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
        {agentRuns.length > 0 && (
          <section className="agent-results">
            <h2>{tr("Résultats par compte", "Account results")}</h2>
            {agentRuns.map((run, index) => (
              <article className="agent-result" key={`${run.source}-${run.platform}-${index}`}>
                <div className="agent-result-heading">
                  <strong>{run.platform}</strong>
                  <span className="status-stamp">{runStatuses[run.state]}</span>
                </div>
                {run.profile && <a href={run.profile} target="_blank" rel="noreferrer">{tr("Voir le profil", "View profile")}</a>}
                {run.facebookProfileAccess && <p>{tr(`Ce profil Facebook est ${run.facebookProfileAccess}.`, `This Facebook profile is ${run.facebookProfileAccess}.`)}</p>}
                {run.platform === "Instagram" && run.message && <p>{run.message}</p>}
                {run.recordCount !== undefined && <p>{run.recordCount} {tr("élément(s) trouvé(s)", "items found")}</p>}
                {profileDetails(run)}
                {run.platform === "LinkedIn" && !run.records?.length && <p>{tr("Détails LinkedIn indisponibles.", "LinkedIn profile details are unavailable.")}</p>}
                {run.instagramPosts?.length ? (
                  <>
                    <h3>{tr("Publications Instagram", "Instagram posts")}</h3>
                    <Table>
                      <TableHeader><TableRow><TableHeaderCell>Post</TableHeaderCell><TableHeaderCell>Date</TableHeaderCell><TableHeaderCell>Caption</TableHeaderCell></TableRow></TableHeader>
                      <TableBody>{run.instagramPosts.map((post) => (
                        <TableRow key={post.url}>
                          <TableCell><a href={post.url} target="_blank" rel="noreferrer">{post.kind || tr("Voir", "View post")}</a></TableCell>
                          <TableCell>{post.date?.slice(0, 10)}</TableCell>
                          <TableCell style={{ whiteSpace: "pre-wrap" }}>{post.caption}</TableCell>
                        </TableRow>
                      ))}</TableBody>
                    </Table>
                  </>
                ) : null}
                {run.linkedinInteractions?.length ? (
                  <>
                    <h3>{tr("Interactions LinkedIn", "LinkedIn interactions")}</h3>
                    <Table>
                      <TableHeader><TableRow><TableHeaderCell>Owner</TableHeaderCell><TableHeaderCell>Post</TableHeaderCell><TableHeaderCell>Caption</TableHeaderCell><TableHeaderCell>Interaction</TableHeaderCell></TableRow></TableHeader>
                      <TableBody>{run.linkedinInteractions.map((interaction, idx) => (
                        <TableRow key={idx}>
                          <TableCell>{interaction.ownerUrl
                            ? <a href={interaction.ownerUrl} target="_blank" rel="noreferrer">{interaction.ownerName || "LinkedIn profile"}</a>
                            : interaction.ownerName || "Unavailable"}</TableCell>
                          <TableCell>{interaction.postUrl && <a href={interaction.postUrl} target="_blank" rel="noreferrer">{tr("Voir", "View post")}</a>}</TableCell>
                          <TableCell style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{interaction.postCaption}</TableCell>
                          <TableCell>{interaction.commentary}</TableCell>
                        </TableRow>
                      ))}</TableBody>
                    </Table>
                  </>
                ) : null}
                {run.linkedinPostComments?.length ? (
                  <>
                    <h3>{tr("Commentaires LinkedIn", "Comments on LinkedIn posts")}</h3>
                    <Table>
                      <TableHeader><TableRow><TableHeaderCell>Commenter</TableHeaderCell><TableHeaderCell>Comment</TableHeaderCell><TableHeaderCell>Post</TableHeaderCell></TableRow></TableHeader>
                      <TableBody>{run.linkedinPostComments.map((comment, idx) => (
                        <TableRow key={comment.commentUrl ?? idx}>
                          <TableCell>{comment.commenterName || "Unavailable"}</TableCell>
                          <TableCell>{comment.text}{comment.commentUrl && <p><a href={comment.commentUrl} target="_blank" rel="noreferrer">{tr("Voir commentaire", "View comment")}</a></p>}</TableCell>
                          <TableCell>{comment.postUrl && <a href={comment.postUrl} target="_blank" rel="noreferrer">{tr("Voir", "View post")}</a>}</TableCell>
                        </TableRow>
                      ))}</TableBody>
                    </Table>
                  </>
                ) : null}
                {run.facebookPreviews?.length ? (
                  <>
                    <h3>{tr("Mentions Facebook", "Facebook mentions")}</h3>
                    <Table>
                      <TableHeader><TableRow><TableHeaderCell>Type</TableHeaderCell><TableHeaderCell>Source</TableHeaderCell><TableHeaderCell>{tr("Correspondance", "Match")}</TableHeaderCell><TableHeaderCell>{tr("Résultat", "Result")}</TableHeaderCell></TableRow></TableHeader>
                      <TableBody>{run.facebookPreviews.map((preview) => (
                        <TableRow key={preview.url}>
                          <TableCell>{preview.kind}</TableCell>
                          <TableCell>{preview.groupOrPageName}</TableCell>
                          <TableCell>{preview.nameInPreview ? tr("Nom trouvé", "Name found") : preview.tagged ? tr("Tag trouvé", "Tag found") : tr("À revoir", "Review")}</TableCell>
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
          </section>
        )}
        <div style={{ display: "flex", gap: 12, marginTop: 20, flexWrap: "wrap" }}>
          <Button appearance="primary" icon={<ArrowLeftRegular />} onClick={() => { window.location.href = "/check"; }}>
            {tr("Lancer une autre vérification", "Run another self-check")}
          </Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadWorkbook, "privacyguard-results.xlsx")}>
            {tr("Télécharger tout en Excel", "Download all as Excel")}
          </Button>
          {agentRuns.some((run) => run.imageCount) && (
            <Button icon={<ArrowDownloadRegular />} onClick={() => void download(api.downloadInstagramImages, "instagram-images.zip")}>
              {tr("Télécharger les images Instagram", "Download Instagram images")}
            </Button>
          )}
        </div>
      </main>
    </AppShell>
  );
}
