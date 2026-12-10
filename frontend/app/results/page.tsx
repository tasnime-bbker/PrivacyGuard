"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";

import { Button, MessageBar, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow } from "@fluentui/react-components";
import { ArrowDownloadRegular } from "@fluentui/react-icons";
import { FileText, FolderLock, ArrowRight, ArrowUpRight, Search, Download, Globe2, UsersRound } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { ScanJourney } from "@/components/ScanJourney";
import { useConfirm } from "@/components/ui";
import { api } from "../../src/api";
import type { ExposureFinding, PlatformAgentRun, ScanPageState, SearchDiagnostics } from "../../src/api/types";
import { useI18n } from "@/lib/i18n";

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

function ResultsContent() {
  const { tr } = useI18n();
  const confirm = useConfirm();
  const [state, setState] = useState<ScanPageState | null>(null);
  const [tab, setTab] = useState<"web" | "accounts" | "actions">("web");
  const [query, setQuery] = useState("");
  const [exactOnly, setExactOnly] = useState(false);
  const [visible, setVisible] = useState(ROWS_PER_BATCH);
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
        const { state, findings, agentRuns, diagnostics } = await api.getResultsPage();
        setState(state);
        setFindings(findings);
        setAgentRuns(agentRuns);
        setSearchDiagnostics(diagnostics);
        return state;
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : tr("Impossible de charger les résultats.", "Results could not be loaded."));
      } finally {
        setLoading(false);
      }
    },
    [tr]
  );

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (state !== "collecting" || error) return;
    let active = true;
    let timer: number;
    async function refresh() {
      const current = await load(false);
      if (active && current === "collecting") timer = window.setTimeout(refresh, 1500);
    }
    timer = window.setTimeout(refresh, 1500);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [state, error, load]);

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

  if (state !== "ready") {
    const canResume = state === "profiles" || state === "collecting";
    return (
      <main className="empty-page">
        {loading && !state ? <p role="status">{tr("Vérification de votre recherche…", "Checking your scan…")}</p> : (
          <div className="empty-state">
            <Search size={24} />
            <h1>{error ? tr("Recherche indisponible", "Scan unavailable")
              : state === "collecting" ? tr("Votre recherche est en cours", "Your scan is still running")
              : state === "profiles" ? tr("Il reste à choisir vos profils", "Choose your profiles first")
              : tr("Lancez d’abord une recherche", "Run a scan first")}</h1>
            <p>{error ? tr("Réessayez pour retrouver votre recherche.", "Try again to retrieve your scan.")
              : state === "collecting" ? tr("Vous pourrez consulter les résultats à la fin de la collecte.", "Your findings will open when the scan finishes.")
              : state === "profiles" ? tr("Confirmez vos comptes ou continuez avec la recherche publique.", "Confirm your accounts or continue with the public web search.")
              : tr("Vos résultats apparaîtront après la recherche sur vos données publiques.", "Your findings will appear after a public exposure scan.")}</p>
            {error ? <button type="button" className="pg-button" onClick={() => void load()}>{tr("Réessayer", "Try again")}</button>
              : <Link className="pg-button" href={canResume ? "/candidates" : "/check"}>
                {canResume ? tr("Reprendre ma recherche", "Resume my scan") : tr("Lancer une recherche", "Start a scan")}<ArrowRight size={16} />
              </Link>}
          </div>
        )}
      </main>
    );
  }

  const term = query.trim().toLowerCase();
  const filtered = findings.filter((finding) =>
    (!exactOnly || finding.exactMatch) &&
    (!term || [finding.title, finding.domain, finding.snippet].some((value) => value.toLowerCase().includes(term)))
  );

  return (
    <main className="scan-page results-page">
      <div className="pg-console-panel results-overview">
        <ScanJourney current="results" />
        <header className="pg-page-heading results-heading">
          <div>
            <h1>{tr("Vos résultats", "Your findings")}</h1>
            <p>{tr("Vérifiez chaque correspondance avant d’agir.", "Check each match before taking action.")}</p>
          </div>
          <Link className="pg-button" href="/espace/donnees">{tr("Analyser les résultats", "Analyse my findings")}<ArrowRight size={16} /></Link>
        </header>
        <div className="results-tabs" role="group" aria-label={tr("Sections des résultats", "Findings sections")}>
          <button type="button" aria-pressed={tab === "web"} onClick={() => setTab("web")}>
            <Globe2 size={18} aria-hidden="true" />{tr("Web", "Web")}<span>{findings.length}</span>
          </button>
          <button type="button" aria-pressed={tab === "accounts"} onClick={() => setTab("accounts")}>
            <UsersRound size={18} aria-hidden="true" />{tr("Comptes", "Accounts")}<span>{agentRuns.length}</span>
          </button>
          <button type="button" aria-pressed={tab === "actions"} onClick={() => setTab("actions")}>
            <Download size={18} aria-hidden="true" />{tr("Actions et exports", "Actions and exports")}
          </button>
        </div>
      </div>
      {error && <MessageBar className="results-message" intent="error">{error}</MessageBar>}

      {tab === "web" && (
        <section className="pg-panel results-content" aria-label={tr("Résultats web", "Web findings")}>
          {searchDiagnostics?.status === "failed" && (
            <MessageBar intent="warning">{searchDiagnostics.error || tr("La recherche web a échoué.", "The web search could not finish.")}</MessageBar>
          )}
          {findings.length > 0 && (
            <div className="results-toolbar">
              <label>{tr("Filtrer les résultats web", "Filter web findings")}
                <input className="pg-input" type="search" value={query} placeholder={tr("Site, titre ou extrait", "Site, title, or excerpt")}
                  onChange={(event) => { setQuery(event.target.value); setVisible(ROWS_PER_BATCH); }} />
              </label>
              <label className="results-checkbox"><input type="checkbox" checked={exactOnly}
                onChange={(event) => { setExactOnly(event.target.checked); setVisible(ROWS_PER_BATCH); }} />
                {tr("Correspondances exactes", "Exact matches only")}
              </label>
            </div>
          )}
          {filtered.length ? (
            <>
              <ul className="results-list">
                {filtered.slice(0, visible).map((finding, index) => (
                  <li key={finding.url + "-" + index}>
                    <div className="min-w-0">
                      <span className="result-source">{finding.domain}</span>
                      <a className="result-title" href={finding.url} target="_blank" rel="noreferrer">
                        {finding.title || finding.url}<ArrowUpRight size={17} className="shrink-0" aria-hidden="true" />
                      </a>
                    </div>
                    <span className="result-match" data-match={finding.exactMatch}>
                      {finding.exactMatch ? tr("Correspondance exacte", "Exact match") : tr("À vérifier", "Review")}
                    </span>
                    {finding.snippet && (
                      <details className="result-preview">
                        <summary>{tr("Voir l’extrait", "Show excerpt")}</summary>
                        <p className="result-snippet">{finding.snippet}</p>
                      </details>
                    )}
                    <Link className="result-removal" href={"/letters?url=" + encodeURIComponent(finding.url)
                      + "&domain=" + encodeURIComponent(finding.domain) + "&title=" + encodeURIComponent(finding.title)}>
                      {tr("Demander le retrait", "Request removal")}
                    </Link>
                  </li>
                ))}
              </ul>
              {filtered.length > visible && <Button className="mt-3" onClick={() => setVisible((current) => current + ROWS_PER_BATCH)}>
                {tr("Afficher plus de résultats", "Show more findings")}
              </Button>}
            </>
          ) : (
            <p className="candidate-empty">{findings.length ? tr("Aucun résultat ne correspond à ce filtre.", "No findings match this filter.") :
              tr("Aucun résultat web trouvé pour cette recherche.", "This scan found no web results.")}</p>
          )}
          {searchDiagnostics && searchDiagnostics.queries.length > 0 && (
            <details className="results-details">
              <summary>{tr("Détails de la recherche web", "Web search details")}</summary>
              <ul className="search-query-summary">
                {searchDiagnostics.queries.map((entry, index) => (
                  <li key={index}>
                    <strong>{queryLabels[entry.type] ?? entry.type}</strong>{" "}
                    {entry.state === "complete" ? (entry.resultCount ?? 0) :
                      entry.state === "failed" ? tr("Échec", "Failed") : entry.state}
                    {entry.state === "failed" && entry.message && <p>{entry.message}</p>}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}

      {tab === "accounts" && (
        <section className="results-content" aria-label={tr("Résultats par compte", "Account findings")}>
          {agentRuns.length ? (

            agentRuns.map((run, index) => (
              <details className="agent-result pg-panel" key={`${run.source}-${run.platform}-${index}`}>
                <summary className="agent-result-heading">
                  <strong>{run.platform}</strong>
                  <span className="status-stamp">{runStatuses[run.state]}</span>
                </summary><div className="account-finding-details result-table-scroll">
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
              </div></details>
            ))
          ) : <p className="candidate-empty">{tr("Aucun compte sélectionné pour cette recherche.", "This scan did not include any account checks.")}</p>}
        </section>
      )}

      {tab === "actions" && (
        <section className="pg-panel results-content" aria-label={tr("Actions et exports", "Actions and exports")}>
          <div className="result-next-actions">
            <Link href="/letters"><FileText size={20} /><strong>{tr("Demander un retrait", "Request removal")}</strong><ArrowRight size={15} /></Link>
            <Link href="/reports"><FolderLock size={20} /><strong>{tr("Préparer un signalement", "Prepare a report")}</strong><ArrowRight size={15} /></Link>
          </div>
          <details className="results-details">
            <summary>{tr("Exports et gestion du scan", "Exports and scan management")}</summary>
            <div className="result-action-block">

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
              if (!sessionId || !await confirm({
                title: tr("Supprimer la recherche", "Delete scan"),
                message: tr(
                  "Supprimer cette analyse de votre compte ? Les fichiers locaux resteront sur cet appareil.",
                  "Delete this scan from your account? Local result files will remain on this device."
                ),
                confirmLabel: tr("Supprimer", "Delete"),
                tone: "danger",
              })) return;
              try {
                await api.deleteSession(sessionId);
                window.location.assign("/check");
              } catch {
                setError(tr("Impossible de supprimer l'analyse. Réessayez.", "Your scan could not be deleted. Try again."));
              }
            }}
          >
            {tr("Supprimer ce scan", "Delete this scan")}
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
            {tr("Voir les options de retrait", "View removal options")}
          </Button>
          {verifiedEmail && (
            <Button
              disabled={loading}
              onClick={async () => {
                const sessionId = window.sessionStorage.getItem("privacyGuardSession");
                if (!sessionId || !await confirm({
                  title: tr("Vérifier votre adresse e-mail", "Check your email address"),
                  message: tr(
                    "Vérifier votre email avec XposedOrNot et son empreinte avec Gravatar ?",
                    "Check your verified email with XposedOrNot and check its hash with Gravatar?"
                  ),
                  confirmLabel: tr("Vérifier", "Check"),
                  tone: "primary",
                })) return;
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

          </details>
        </section>
      )}
      <div className="results-footer">
        <Link className="pg-text-link" href="/check">{tr("Lancer une nouvelle recherche", "Start a new scan")}<ArrowRight size={16} /></Link>
      </div>
    </main>
  );
}

export default function ResultsPage() {
  return <AppShell requireAuth><ResultsContent /></AppShell>;
}
