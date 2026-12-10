"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { Button, MessageBar, ProgressBar, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow } from "@fluentui/react-components";
import { ArrowDownloadRegular, ArrowLeftRegular } from "@fluentui/react-icons";
import { FileText, FolderLock, ArrowRight } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import {
  ResultFindingMatchControl,
  ResultsIntelligencePanel,
  useResultsIntelligence,
} from "../../components/ResultsIntelligencePanel";
import { api } from "../../src/api";
import type { ExposureFinding, PlatformAgentRun, SearchDiagnostics } from "../../src/api/types";
import { useI18n } from "@/lib/i18n";
import { useConfirm } from "@/components/ui";

const ROWS_PER_BATCH = 25;

function ResultsTable<T>({
  heading,
  items,
  renderRow,
  tr,
}: {
  heading: ReactNode;
  items: T[];
  renderRow: (item: T, index: number) => ReactNode;
  tr: (fr: string, en: string) => string;
}) {
  const [visible, setVisible] = useState(ROWS_PER_BATCH);
  const remaining = items.length - visible;
  return (
    <>
      <Table>
        {heading}
        <TableBody>{items.slice(0, visible).map(renderRow)}</TableBody>
      </Table>
      {remaining > 0 && (
        <Button style={{ marginTop: 8 }} onClick={() => setVisible(visible + ROWS_PER_BATCH)}>
          {tr(
            `Afficher ${Math.min(remaining, ROWS_PER_BATCH)} de plus (${visible} sur ${items.length})`,
            `Show ${Math.min(remaining, ROWS_PER_BATCH)} more (${visible} of ${items.length} shown)`
          )}
        </Button>
      )}
    </>
  );
}

function FacebookSearchSummary({
  run,
  tr,
}: {
  run: PlatformAgentRun;
  tr: (fr: string, en: string) => string;
}) {
  const previews = run.facebookPreviews ?? [];
  const matching = previews.filter((preview) => preview.nameInPreview || preview.tagged).length;
  const coverage = run.facebookSearch;
  return (
    <>
      {coverage?.pagesSearched !== undefined && (
        <p>
          <strong>{tr("Pages Google analysées", "Google pages fetched")}</strong> {coverage.pagesSearched}
        </p>
      )}
      <p>
        {tr(
          `${previews.length} liens Facebook enregistrés. ${matching} affichent le nom ou un tag dans l'aperçu Google.`,
          `${previews.length} Facebook links saved. ${matching} show the name or tag in the Google preview.`
        )}
      </p>
      {coverage?.resultsSeen !== undefined && (
        <p>{tr(`Google a renvoyé ${coverage.resultsSeen} résultats.`, `Google returned ${coverage.resultsSeen} search results.`)}</p>
      )}
      {(coverage?.state === "partial" || coverage?.state === "failed") && coverage.message && <p>{coverage.message}</p>}
    </>
  );
}

export default function ResultsPage() {
  const { tr } = useI18n();
  const confirm = useConfirm();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [findings, setFindings] = useState<ExposureFinding[]>([]);
  const [agentRuns, setAgentRuns] = useState<PlatformAgentRun[]>([]);
  const [searchDiagnostics, setSearchDiagnostics] = useState<SearchDiagnostics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [verifiedEmail, setVerifiedEmail] = useState(false);
  const [emailChecks, setEmailChecks] = useState<{ provider: string; status: string; items: unknown[] }[]>([]);
  const [inventory, setInventory] = useState<
    { platform: string; profile: string; priority: string; procedure: { help_url: string | null; steps: string[] } }[]
  >([]);

  const runStatuses: Record<PlatformAgentRun["state"], string> = {
    complete: tr("Terminé", "Complete"),
    partial: tr("Résultats partiels", "Partial results"),
    missing_config: tr("Indisponible", "Unavailable"),
    failed: tr("Indisponible", "Unavailable"),
    rejected: tr("Compte indisponible", "Account unavailable"),
    unsupported: tr("Indisponible", "Unavailable"),
  };

  const queryLabels: Record<string, string> = {
    name: tr("Nom", "Name"),
    email: tr("Email", "Email"),
    phone: tr("Téléphone", "Phone"),
  };

  function profileDetails(run: PlatformAgentRun) {
    const fields =
      run.platform === "LinkedIn"
        ? [
          [tr("Nom", "Name"), "fullName"],
          [tr("Titre", "Headline"), "headline"],
          [tr("Entreprise", "Company"), "companyName"],
          [tr("Lieu", "Location"), "addressWithCountry"],
          [tr("À propos", "About"), "about"],
        ]
        : run.platform === "Instagram"
          ? [
            [tr("Nom", "Name"), "name"],
            [tr("Identifiant", "Username"), "username"],
            ["Bio", "bio"],
            [tr("Catégorie", "Category"), "category"],
            [tr("Abonnés", "Followers"), "followers"],
            [tr("Abonnements", "Following"), "following"],
            ["Publications", "post_count"],
          ]
          : [
            [tr("Nom", "Name"), "name"],
            [tr("À propos", "About"), "about"],
            [tr("Parcours & études", "Work and education"), "about_work_and_education"],
            [tr("Lieux", "Places"), "about_places"],
          ];
    const records = run.platform === "LinkedIn" ? run.records ?? [] : [run.profileData];
    return records.flatMap((item, index) => {
      if (!item || typeof item !== "object" || Array.isArray(item)) return [];
      const values = item as Record<string, unknown>;
      const details = fields.flatMap(([label, key]) => {
        const value = values[key];
        return typeof value === "number" || (typeof value === "string" && value.trim())
          ? [
            <p key={key}>
              <strong>{label}</strong> {value}
            </p>,
          ]
          : [];
      });
      return details.length ? [<div key={index} aria-label={`${run.platform} profile`}>{details}</div>] : [];
    });
  }

  const load = useCallback(
    async (showProgress = true) => {
      if (showProgress) setLoading(true);
      setError("");
      try {
        const { findings, agentRuns, diagnostics } = await api.getResultsPage();
        setFindings(findings);
        setAgentRuns(agentRuns);
        setSearchDiagnostics(diagnostics);
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : tr("Impossible de charger les résultats.", "Results could not be loaded."));
      } finally {
        setLoading(false);
      }
    },
    [tr]
  );

  useEffect(() => {
    setSessionId(typeof window !== "undefined" ? window.sessionStorage.getItem("privacyGuardSession") : null);
    void load();
  }, [load]);

  const intel = useResultsIntelligence(
    sessionId,
    !loading && (searchDiagnostics?.status === "complete" || findings.length > 0 || agentRuns.length > 0),
    tr
  );

  useEffect(() => {
    if (searchDiagnostics?.status !== "running" || error) return;
    const timer = window.setTimeout(() => void load(false), 1500);
    return () => window.clearTimeout(timer);
  }, [searchDiagnostics, error, load]);

  useEffect(() => {
    fetch("/api/auth/status")
      .then((response) => response.json())
      .then((status) => setVerifiedEmail(status.verified === true))
      .catch(() => { });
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
      setError(tr("Le fichier n'a pas pu être téléchargé.", "The file could not be downloaded."));
    }
  }

  const exactMatches = findings.filter((finding) => finding.exactMatch).length;
  const facebookIssues = agentRuns.filter((run) => run.platform === "Facebook" && run.state !== "complete" && run.message);

  return (
    <AppShell requireAuth>
      <main>
        <h1 className="check-title">{tr("Vos résultats d'exposition", "Your self-check results")}</h1>

        {error && (
          <MessageBar intent="error" style={{ marginTop: 20 }}>
            {error} <Button onClick={() => void load()}>{tr("Réessayer", "Retry")}</Button>
          </MessageBar>
        )}
        {facebookIssues.map((run, index) => (
          <MessageBar key={index} intent="warning" style={{ marginTop: 16 }}>
            <strong>{tr("Analyse du profil Facebook", "Facebook profile scan")}</strong> {run.message}
          </MessageBar>
        ))}
        <WorkflowProgress enabled showResultsLink={false} showFailureDetails={false} onStopped={() => void load()} />

        <section aria-labelledby="public-search-heading" className="mt-6">
          <h2 id="public-search-heading" className="text-xl font-extrabold mb-2">
            {tr("Recherche publique", "Public Search")}
          </h2>
          {loading && <ProgressBar />}
          {searchDiagnostics?.status === "failed" && (
            <MessageBar intent="error">
              {searchDiagnostics.error || tr("La recherche publique n'a pas pu aboutir.", "The public search could not be completed.")}
            </MessageBar>
          )}
          {searchDiagnostics?.status === "running" && (
            <p role="status">{tr("La recherche publique est toujours en cours.", "Public Search is still running.")}</p>
          )}
          {searchDiagnostics?.status === "stopped" && <p>{tr("La recherche publique a été arrêtée.", "Public Search was stopped.")}</p>}
          {searchDiagnostics?.status === "not_started" && (
            <p>{tr("La recherche publique n'a pas encore démarré.", "Public Search has not started.")}</p>
          )}

          {searchDiagnostics && searchDiagnostics.queries.length > 0 && (
            <ul className="search-query-summary" aria-label={tr("Bilan recherche publique", "Public Search outcomes")}>
              {searchDiagnostics.queries.map((query, index) => (
                <li key={index}>
                  <strong>{queryLabels[query.type] ?? query.type}</strong>{" "}
                  {query.state === "complete" && query.resultCount !== undefined
                    ? `${query.resultCount} ${tr(
                      query.resultCount === 1 ? "résultat" : "résultats",
                      query.resultCount === 1 ? "result" : "results"
                    )}`
                    : query.state === "failed"
                      ? tr("Échec", "Failed")
                      : query.state === "running"
                        ? tr("Recherche…", "Searching…")
                        : query.state}
                  {query.state === "failed" && query.message && query.message !== searchDiagnostics.error && <p>{query.message}</p>}
                </li>
              ))}
            </ul>
          )}

          {!loading && searchDiagnostics?.status === "complete" && (
            <p className="results-summary">
              {tr(
                `${exactMatches} correspondance(s) exacte(s) sur ${findings.length} résultat(s) trouvé(s)`,
                `${exactMatches} exact matches across ${findings.length} returned results`
              )}
            </p>
          )}

          {findings.length > 0 && (
            <Table style={{ marginTop: 20 }}>
              <TableHeader>
                <TableRow>
                  <TableHeaderCell>{tr("Correspondance", "Match")}</TableHeaderCell>
                  <TableHeaderCell>{tr("Type", "Type")}</TableHeaderCell>
                  <TableHeaderCell>{tr("Domaine", "Domain")}</TableHeaderCell>
                  <TableHeaderCell>{tr("Résultat", "Result")}</TableHeaderCell>
                  <TableHeaderCell>{tr("Action", "Action")}</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {findings.map((item) => (
                  <TableRow key={`${item.url}-${item.searched}`}>
                    <TableCell>
                      <span className="status-stamp">
                        {item.exactMatch ? tr("Exact", "Exact") : tr("À vérifier", "Review")}
                      </span>
                    </TableCell>
                    <TableCell>{item.searchedType}</TableCell>
                    <TableCell>{item.domain}</TableCell>
                    <TableCell>
                      <a href={item.url} target="_blank" rel="noreferrer">
                        {item.title || item.url}
                      </a>
                      <p className="result-snippet">{item.snippet}</p>
                      <ResultFindingMatchControl
                        matches={intel.getMatchesForDomain(item.domain)}
                        intel={intel}
                        tr={tr}
                      />
                    </TableCell>
                    <TableCell>
                      <Link
                        href={`/letters?url=${encodeURIComponent(item.url)}&domain=${encodeURIComponent(item.domain)}&title=${encodeURIComponent(item.title || item.domain)}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#0f766e] hover:bg-teal-800 text-white text-xs font-semibold whitespace-nowrap"
                      >
                        <FileText className="w-3.5 h-3.5" />
                        {tr("Demande suppression / rectification", "Request erasure / rectification")}
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </section>

        {agentRuns.length > 0 && (
          <section className="agent-results">
            <h2>{tr("Résultats par compte", "Account results")}</h2>
            {agentRuns.map((run, index) => (
              <article className="agent-result" key={`${run.source}-${run.platform}-${index}`}>
                <div className="agent-result-heading">
                  <strong>{run.platform}</strong>
                  <span className="status-stamp">{runStatuses[run.state]}</span>
                </div>
                {run.profile && (
                  <div className="flex flex-wrap items-center gap-3">
                    <a href={run.profile} target="_blank" rel="noreferrer">
                      {tr("Voir le profil", "View profile")}
                    </a>
                    <Link
                      href={`/letters?url=${encodeURIComponent(run.profile)}&domain=${encodeURIComponent(run.platform.toLowerCase() + ".com")}&title=${encodeURIComponent(run.platform)}&platform=${encodeURIComponent(run.platform)}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#0f766e] border border-teal-200 text-xs font-semibold"
                    >
                      <FileText className="w-3 h-3" />
                      {tr("Demande suppression / rectification", "Request erasure / rectification")}
                    </Link>
                  </div>
                )}
                {run.platform === "Instagram" && run.message && <p>{run.message}</p>}
                {run.recordCount !== undefined && (
                  <p>
                    {run.recordCount} {tr("éléments trouvés", "items found")}
                  </p>
                )}
                <ResultFindingMatchControl
                  matches={intel.getMatchesForDomain(run.platform)}
                  intel={intel}
                  tr={tr}
                />
                {profileDetails(run)}
                {run.platform === "LinkedIn" && !run.records?.length && (
                  <p>{tr("Les détails du profil LinkedIn sont indisponibles.", "LinkedIn profile details are unavailable.")}</p>
                )}
                {run.instagramPosts?.length ? (
                  <>
                    <h3>{tr("Publications Instagram", "Instagram posts")}</h3>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHeaderCell>{tr("Publication", "Post")}</TableHeaderCell>
                          <TableHeaderCell>{tr("Date", "Date")}</TableHeaderCell>
                          <TableHeaderCell>{tr("Légende", "Caption")}</TableHeaderCell>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {run.instagramPosts.map((post) => (
                          <TableRow key={post.url}>
                            <TableCell>
                              <a href={post.url} target="_blank" rel="noreferrer">
                                {post.kind || tr("Voir la publication", "View post")}
                              </a>
                            </TableCell>
                            <TableCell>{post.date?.slice(0, 10)}</TableCell>
                            <TableCell style={{ whiteSpace: "pre-wrap" }}>{post.caption}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </>
                ) : null}

                {run.linkedinInteractions?.length ? (
                  <>
                    <h3>{tr("Interactions LinkedIn", "LinkedIn interactions")}</h3>
                    <ResultsTable
                      tr={tr}
                      items={run.linkedinInteractions}
                      heading={
                        <TableHeader>
                          <TableRow>
                            <TableHeaderCell>{tr("Auteur", "Post owner")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Lien", "Post link")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Texte", "Post caption")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Interaction", "Interaction")}</TableHeaderCell>
                          </TableRow>
                        </TableHeader>
                      }
                      renderRow={(interaction, idx) => (
                        <TableRow key={idx}>
                          <TableCell>
                            {interaction.ownerUrl ? (
                              <a href={interaction.ownerUrl} target="_blank" rel="noreferrer">
                                {interaction.ownerName || tr("Profil LinkedIn", "LinkedIn profile")}
                              </a>
                            ) : (
                              interaction.ownerName || tr("Indisponible", "Unavailable")
                            )}
                          </TableCell>
                          <TableCell>
                            {interaction.postUrl && (
                              <a href={interaction.postUrl} target="_blank" rel="noreferrer">
                                {tr("Voir le post", "View post")}
                              </a>
                            )}
                          </TableCell>
                          <TableCell style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{interaction.postCaption}</TableCell>
                          <TableCell>{interaction.commentary}</TableCell>
                        </TableRow>
                      )}
                    />
                  </>
                ) : null}

                {run.linkedinPostComments?.length ? (
                  <>
                    <h3>{tr("Commentaires LinkedIn", "Comments on LinkedIn posts")}</h3>
                    <ResultsTable
                      tr={tr}
                      items={run.linkedinPostComments}
                      heading={
                        <TableHeader>
                          <TableRow>
                            <TableHeaderCell>{tr("Auteur du commentaire", "Commenter name")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Commentaire", "Comment")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Publication", "Post")}</TableHeaderCell>
                          </TableRow>
                        </TableHeader>
                      }
                      renderRow={(comment, idx) => (
                        <TableRow key={comment.commentUrl ?? idx}>
                          <TableCell>{comment.commenterName || tr("Indisponible", "Unavailable")}</TableCell>
                          <TableCell>
                            {comment.text}
                            {comment.commentUrl && (
                              <p>
                                <a href={comment.commentUrl} target="_blank" rel="noreferrer">
                                  {tr("Voir le commentaire", "View comment")}
                                </a>
                              </p>
                            )}
                          </TableCell>
                          <TableCell>
                            {comment.postUrl && (
                              <a href={comment.postUrl} target="_blank" rel="noreferrer">
                                {tr("Voir le post", "View post")}
                              </a>
                            )}
                          </TableCell>
                        </TableRow>
                      )}
                    />
                  </>
                ) : null}

                {run.facebookPreviews && (
                  <>
                    <h3>{tr("Aperçus Facebook indexés sur Google", "Facebook previews from Google")}</h3>
                    <FacebookSearchSummary run={run} tr={tr} />
                    {run.facebookPreviews.length > 0 && (
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHeaderCell>{tr("Type", "Result type")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Groupe ou page", "Group or page name")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Correspondance", "Match")}</TableHeaderCell>
                            <TableHeaderCell>{tr("Résultat", "Result")}</TableHeaderCell>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {run.facebookPreviews.map((preview) => (
                            <TableRow key={preview.url}>
                              <TableCell>{preview.kind}</TableCell>
                              <TableCell>{preview.groupOrPageName}</TableCell>
                              <TableCell>
                                {preview.nameInPreview
                                  ? tr("Nom trouvé", "Name found")
                                  : preview.tagged
                                    ? tr("Tag trouvé", "Tag found")
                                    : tr("À vérifier", "Review")}
                              </TableCell>
                              <TableCell>
                                <a href={preview.url} target="_blank" rel="noreferrer">
                                  {preview.title || preview.url}
                                </a>
                                {preview.snippet && <p className="result-snippet">{preview.snippet}</p>}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    )}
                  </>
                )}
              </article>
            ))}
          </section>
        )}

        <ResultsIntelligencePanel intel={intel} tr={tr} />

        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 20 }}>
          <Button appearance="primary" icon={<ArrowLeftRegular />} onClick={() => { window.location.href = "/check"; }}>
            {tr("Relancer un Self-Search", "Run another self-check")}
          </Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadResultsJson, "privacyguard-results.json")}>
            {tr("Télécharger en JSON", "Download all as JSON")}
          </Button>
          <Button icon={<ArrowDownloadRegular />} disabled={loading} onClick={() => void download(api.downloadWorkbook, "privacyguard-results.xlsx")}>
            {tr("Télécharger en Excel", "Download all as Excel")}
          </Button>
          <Button
            disabled={loading}
            onClick={async () => {
              const sessionId = window.sessionStorage.getItem("privacyGuardSession");
              if (!sessionId) return;
              const ok = await confirm({
                title: tr("Supprimer l'analyse", "Delete Scan"),
                message: tr(
                  "Supprimer cette analyse de votre compte ? Les fichiers locaux resteront sur cet appareil.",
                  "Delete this scan from your account? Local result files will remain on this device."
                ),
                confirmLabel: tr("Supprimer", "Delete"),
                tone: "danger",
              });
              if (!ok) return;
              try {
                await api.deleteSession(sessionId);
                window.location.assign("/check");
              } catch {
                setError(tr("Impossible de supprimer l'analyse. Réessayez.", "Your scan could not be deleted. Try again."));
              }
            }}
          >
            {tr("Supprimer mes données", "Delete my data now")}
          </Button>
          <Button
            disabled={loading}
            onClick={async () => {
              const sessionId = window.sessionStorage.getItem("privacyGuardSession");
              if (!sessionId) return;
              try {
                const response = await fetch(`/api/results/${encodeURIComponent(sessionId)}/inventory`);
                if (!response.ok) throw new Error();
                setInventory((await response.json()).accounts);
              } catch {
                setError(tr("L'inventaire des comptes n'a pas pu être chargé.", "The account inventory could not be loaded."));
              }
            }}
          >
            {tr("Inventaire des comptes & suppression", "Account inventory and removal steps")}
          </Button>
          {verifiedEmail && (
            <Button
              disabled={loading}
              onClick={async () => {
                const sessionId = window.sessionStorage.getItem("privacyGuardSession");
                if (!sessionId) return;
                const ok = await confirm({
                  title: tr("Vérification e-mail", "Email Verification"),
                  message: tr(
                    "Vérifier votre email avec XposedOrNot et son empreinte avec Gravatar ?",
                    "Check your verified email with XposedOrNot and check its hash with Gravatar?"
                  ),
                  confirmLabel: tr("Vérifier", "Check"),
                  tone: "primary",
                });
                if (!ok) return;
                try {
                  const path = `/api/session/${encodeURIComponent(sessionId)}`;
                  const consent = await fetch(`${path}/consent`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email_checks: true }),
                  });
                  if (!consent.ok) throw new Error();
                  const response = await fetch(`${path}/email-checks`, { method: "POST" });
                  if (!response.ok) throw new Error();
                  setEmailChecks((await response.json()).email_checks);
                } catch {
                  setError(tr("Les vérifications d'email n'ont pas pu être terminées.", "The verified email checks could not be completed."));
                }
              }}
            >
              {tr("Vérifier mon email confirmé", "Check my verified email")}
            </Button>
          )}
          {agentRuns.some((run) => run.imageCount) && (
            <Button icon={<ArrowDownloadRegular />} onClick={() => void download(api.downloadInstagramImages, "instagram-images.zip")}>
              {tr("Télécharger les images Instagram", "Download Instagram images")}
            </Button>
          )}
        </div>

        {inventory.map((account) => (
          <section className="ledger mt-6 pt-4" key={account.profile}>
            <h2>
              {account.platform} · {account.priority}
            </h2>
            <ol>
              {account.procedure.steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
            {account.procedure.help_url && (
              <a href={account.procedure.help_url} target="_blank" rel="noreferrer">
                {tr("Instructions de la plateforme", "Platform instructions")}
              </a>
            )}
          </section>
        ))}

        {emailChecks.map((check) => (
          <section className="ledger mt-6 pt-4" key={check.provider}>
            <h2>{check.provider}</h2>
            <p>{check.status.replaceAll("_", " ")}</p>
            {check.items.map((item, index) => (
              <p key={index}>{typeof item === "string" ? item : JSON.stringify(item)}</p>
            ))}
          </section>
        ))}

        {/* PASSAGE À L'ACTION SUITE À LA RECHERCHE */}
        <section className="mt-8 rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white p-6 shadow-[5px_5px_0_#c7f241] space-y-4">
          <div className="space-y-1">
            <div className="text-xs font-bold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
              {tr("Passage à l'action (Parcours en 2 étapes)", "Take Action (2-Step Workflow)")}
            </div>
            <h2 className="text-xl font-extrabold text-slate-900 m-0">
              {tr("Agir sur vos résultats d'exposition", "Act on your exposure results")}
            </h2>
            <p className="text-sm text-slate-600 m-0">
              {tr(
                "1. Contactez d'abord le responsable du site ou de la page par email (Lettres RGPD) pour demander la suppression ou modification. 2. En l'absence de réponse sous 30 jours (ou en cas d'usurpation/fraude urgente), saisissez les organismes officiels.",
                "1. First email the website or page controller (GDPR Letters) to request erasure or rectification. 2. If unanswered after 30 days (or for urgent abuse/impersonation), escalate to official authorities."
              )}
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link
              href="/letters"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#0f1722] dark:bg-teal-500 hover:bg-[#0f766e] text-white dark:text-slate-950 text-xs font-bold transition-colors"
            >
              <FileText className="w-4 h-4" />
              {tr("Étape 1 : Contacter le site (Lettres RGPD)", "Step 1: Contact site (GDPR Letters)")}
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link
              href="/reports"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border-2 border-slate-900 bg-[#c7f241] hover:bg-lime-300 text-slate-950 text-xs font-bold transition-colors"
            >
              <FolderLock className="w-4 h-4" />
              {tr("Étape 2 : Saisir un organisme (Signalements)", "Step 2: Report to authorities")}
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </section>
      </main>
    </AppShell>
  );
}
