"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import {
  Button,
  MessageBar,
  ProgressBar,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
} from "@fluentui/react-components";
import { ArrowDownloadRegular, ArrowLeftRegular } from "@fluentui/react-icons";
import {
  Activity,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileText,
  FolderLock,
  Globe,
  Network,
  Trash2,
  UserCheck,
} from "lucide-react";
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

const ROWS_PER_BATCH = 15;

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
    <div className="overflow-x-auto">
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
    </div>
  );
}

function CollapsibleRunBlock({
  title,
  count,
  children,
}: {
  title: string;
  count?: number;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/50 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between gap-3 px-4 py-3 text-left text-xs sm:text-sm font-bold text-slate-900 dark:text-white hover:bg-slate-100/80 dark:hover:bg-slate-800/60 transition-colors cursor-pointer"
      >
        <span className="flex items-center gap-2">
          <span>{title}</span>
          {count !== undefined && (
            <span className="px-2 py-0.5 rounded-full bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-600 text-[11px] font-extrabold text-[#0f766e] dark:text-teal-300">
              {count}
            </span>
          )}
        </span>
        {open ? <ChevronUp className="w-4 h-4 shrink-0" /> : <ChevronDown className="w-4 h-4 shrink-0" />}
      </button>
      {open && <div className="px-4 pb-4 pt-1 border-t border-slate-200 dark:border-slate-800">{children}</div>}
    </div>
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
    <div className="text-xs text-slate-600 dark:text-slate-300 space-y-1 mb-3">
      {coverage?.pagesSearched !== undefined && (
        <p className="m-0">
          <strong>{tr("Pages Google analysées :", "Google pages fetched:")}</strong> {coverage.pagesSearched}
        </p>
      )}
      <p className="m-0">
        {tr(
          `${previews.length} liens Facebook enregistrés. ${matching} affichent le nom ou un tag dans l'aperçu Google.`,
          `${previews.length} Facebook links saved. ${matching} show the name or tag in the Google preview.`
        )}
      </p>
      {coverage?.resultsSeen !== undefined && (
        <p className="m-0">
          {tr(`Google a renvoyé ${coverage.resultsSeen} résultats.`, `Google returned ${coverage.resultsSeen} search results.`)}
        </p>
      )}
      {(coverage?.state === "partial" || coverage?.state === "failed") && coverage.message && (
        <p className="m-0 text-amber-700 dark:text-amber-300">{coverage.message}</p>
      )}
    </div>
  );
}

export default function ResultsPage() {
  const { tr } = useI18n();
  const confirm = useConfirm();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [findings, setFindings] = useState<ExposureFinding[]>([]);
  const [visibleFindings, setVisibleFindings] = useState(ROWS_PER_BATCH);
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

  const queryLabels: Record<string, string> = {
    name: tr("Nom", "Name"),
    email: tr("Email", "Email"),
    phone: tr("Téléphone", "Phone"),
  };

  function profileDetailItems(run: PlatformAgentRun): { label: string; value: string | number }[] {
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
    const out: { label: string; value: string | number }[] = [];
    for (const item of records) {
      if (!item || typeof item !== "object" || Array.isArray(item)) continue;
      const values = item as Record<string, unknown>;
      for (const [label, key] of fields) {
        const value = values[key];
        if (typeof value === "number" || (typeof value === "string" && value.trim())) {
          out.push({ label, value });
        }
      }
    }
    return out;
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
        setError(
          reason instanceof Error
            ? reason.message
            : tr("Impossible de charger les résultats.", "Results could not be loaded.")
        );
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
  const confirmedCount = intel.trouvailles.filter((t) => t.statut === "confirmed").length;

  return (
    <AppShell requireAuth>
      <main className="max-w-[1160px] mx-auto space-y-6 pb-10">
        {/* TOP HEADER & QUICK EXPORT TOOLBAR */}
        <section className="rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#0f766e] space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1">
              <h1 className="text-2xl sm:text-3xl font-black text-slate-900 dark:text-white m-0 tracking-tight">
                {tr("Résultats & Score d'exposition", "Exposure Results & Risk Score")}
              </h1>
              <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 m-0">
                {tr(
                  "Consultez vos résultats web, vos profils collectés, votre score de risque et ce qu'un attaquant pourrait déduire de vos données confirmées.",
                  "Review public web results, scraped accounts, your exposure score, and what an attacker could deduce from verified findings."
                )}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button appearance="primary" icon={<ArrowLeftRegular />} onClick={() => { window.location.href = "/check"; }}>
                {tr("Nouveau Self-Search", "Run another self-check")}
              </Button>
              <Button
                icon={<ArrowDownloadRegular />}
                disabled={loading}
                onClick={() => void download(api.downloadResultsJson, "privacyguard-results.json")}
              >
                JSON
              </Button>
              <Button
                icon={<ArrowDownloadRegular />}
                disabled={loading}
                onClick={() => void download(api.downloadWorkbook, "privacyguard-results.xlsx")}
              >
                Excel
              </Button>
              {agentRuns.some((run) => run.imageCount) && (
                <Button
                  icon={<ArrowDownloadRegular />}
                  onClick={() => void download(api.downloadInstagramImages, "instagram-images.zip")}
                >
                  {tr("Images Instagram", "Instagram images")}
                </Button>
              )}
              <button
                type="button"
                disabled={loading}
                onClick={async () => {
                  const sid = window.sessionStorage.getItem("privacyGuardSession");
                  if (!sid) return;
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
                    await api.deleteSession(sid);
                    window.location.assign("/check");
                  } catch {
                    setError(tr("Impossible de supprimer l'analyse. Réessayez.", "Your scan could not be deleted. Try again."));
                  }
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-rose-300 dark:border-rose-700 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/50 text-xs font-bold transition-colors cursor-pointer disabled:opacity-50"
              >
                <Trash2 className="w-3.5 h-3.5" />
                {tr("Supprimer mes données", "Delete my data")}
              </button>
            </div>
          </div>

          {/* 4 OVERVIEW KPI JUMP CARDS */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
            <a
              href="#public-search-section"
              className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 hover:border-[#0f766e] transition-colors no-underline block"
            >
              <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <Globe className="w-3.5 h-3.5 text-[#0f766e] dark:text-teal-400" />
                {tr("Recherche publique", "Public Search")}
              </div>
              <div className="text-xl font-black text-slate-900 dark:text-white mt-1">
                {findings.length} <span className="text-xs font-semibold text-slate-500">({exactMatches} {tr("exact(s)", "exact")})</span>
              </div>
            </a>

            <a
              href="#account-scraping-section"
              className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 hover:border-[#0f766e] transition-colors no-underline block"
            >
              <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <UserCheck className="w-3.5 h-3.5 text-[#0f766e] dark:text-teal-400" />
                {tr("Comptes scrapés", "Scraped Accounts")}
              </div>
              <div className="text-xl font-black text-slate-900 dark:text-white mt-1">
                {agentRuns.length} <span className="text-xs font-semibold text-slate-500">{tr("plateforme(s)", "platform(s)")}</span>
              </div>
            </a>

            <a
              href="#exposure-score"
              className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 hover:border-[#0f766e] transition-colors no-underline block"
            >
              <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <Activity className="w-3.5 h-3.5 text-[#0f766e] dark:text-teal-400" />
                {tr("Score de risque", "Exposure Score")}
              </div>
              <div className="text-xl font-black text-slate-900 dark:text-white mt-1">
                {intel.risque ? `${intel.risque.evaluation.score} / 100` : tr("En attente", "Pending")}
              </div>
            </a>

            <a
              href="#persona-graph"
              className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 hover:border-[#0f766e] transition-colors no-underline block"
            >
              <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <Network className="w-3.5 h-3.5 text-[#0f766e] dark:text-teal-400" />
                {tr("Fiche Persona", "Persona Graph")}
              </div>
              <div className="text-xl font-black text-slate-900 dark:text-white mt-1">
                {confirmedCount} <span className="text-xs font-semibold text-slate-500">{tr("confirmé(s)", "confirmed")}</span>
              </div>
            </a>
          </div>
        </section>

        {error && (
          <MessageBar intent="error">
            {error} <Button onClick={() => void load()}>{tr("Réessayer", "Retry")}</Button>
          </MessageBar>
        )}
        {facebookIssues.map((run, index) => (
          <MessageBar key={index} intent="warning">
            <strong>{tr("Analyse du profil Facebook", "Facebook profile scan")}</strong> {run.message}
          </MessageBar>
        ))}

        <WorkflowProgress enabled showResultsLink={false} showFailureDetails={false} onStopped={() => void load()} />

        {/* SECTION 1: PUBLIC SEARCH */}
        <section
          id="public-search-section"
          aria-labelledby="public-search-heading"
          className="rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#0f766e] space-y-4 scroll-mt-24"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 id="public-search-heading" className="text-xl font-black text-slate-900 dark:text-white m-0">
                {tr("1. Résultats de la recherche publique", "1. Public Search Results")}
              </h2>
              {!loading && searchDiagnostics?.status === "complete" && (
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-1 mb-0">
                  {tr(
                    `${exactMatches} correspondance(s) exacte(s) sur ${findings.length} résultat(s) trouvé(s)`,
                    `${exactMatches} exact match(es) across ${findings.length} returned results`
                  )}
                </p>
              )}
            </div>

            {searchDiagnostics?.queries.length ? (
              <div className="flex flex-wrap gap-2">
                {searchDiagnostics.queries.map((query, index) => (
                  <span
                    key={index}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-800 dark:text-slate-200"
                  >
                    <strong>{queryLabels[query.type] ?? query.type}</strong>
                    <span>
                      {query.state === "complete" && query.resultCount !== undefined
                        ? `${query.resultCount} ${tr("rés.", "res.")}`
                        : query.state === "failed"
                          ? tr("Échec", "Failed")
                          : query.state === "running"
                            ? tr("En cours…", "Searching…")
                            : query.state}
                    </span>
                  </span>
                ))}
              </div>
            ) : null}
          </div>

          {loading && <ProgressBar />}

          {searchDiagnostics?.status === "failed" && (
            <MessageBar intent="error">
              {searchDiagnostics.error || tr("La recherche publique n'a pas pu aboutir.", "The public search could not be completed.")}
            </MessageBar>
          )}
          {searchDiagnostics?.status === "running" && (
            <p className="text-xs text-slate-600 dark:text-slate-300 m-0">
              {tr("Recherche publique en cours…", "Public web searches are running…")}
            </p>
          )}

          {findings.length === 0 && !loading ? (
            <p className="text-xs text-slate-500 m-0">
              {tr("Aucun résultat de recherche publique enregistré pour cette session.", "No public search findings returned for this session.")}
            </p>
          ) : (
            <div className="space-y-3">
              {findings.slice(0, visibleFindings).map((item) => {
                const domainMatches = intel.getMatchesForDomain(item.domain);
                return (
                  <div
                    key={`${item.url}-${item.searched}`}
                    className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/60 p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1 min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2 text-[11px]">
                          <span
                            className={`px-2 py-0.5 rounded-md font-bold border ${
                              item.exactMatch
                                ? "bg-emerald-100 text-emerald-800 border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-700"
                                : "bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-700"
                            }`}
                          >
                            {item.exactMatch ? tr("Correspondance exacte", "Exact match") : tr("À vérifier", "Review")}
                          </span>
                          <span className="px-2 py-0.5 rounded-md bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 font-semibold text-slate-700 dark:text-slate-200">
                            {queryLabels[item.searchedType] ?? item.searchedType}
                          </span>
                          <span className="font-mono font-semibold text-slate-500 dark:text-slate-400">
                            {item.domain}
                          </span>
                        </div>

                        <a
                          href={item.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1.5 text-sm font-extrabold text-[#0f766e] dark:text-teal-400 hover:underline break-all"
                        >
                          <span>{item.title || item.url}</span>
                          <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                        </a>

                        {item.snippet && (
                          <p className="text-xs text-slate-600 dark:text-slate-300 m-0 leading-relaxed">
                            {item.snippet}
                          </p>
                        )}
                      </div>

                      <Link
                        href={`/letters?url=${encodeURIComponent(item.url)}&domain=${encodeURIComponent(item.domain)}&title=${encodeURIComponent(item.title || item.domain)}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#0f766e] hover:bg-teal-800 text-white text-xs font-bold whitespace-nowrap shrink-0 no-underline"
                      >
                        <FileText className="w-3.5 h-3.5" />
                        {tr("Demande suppression / rectification", "Request erasure / rectification")}
                      </Link>
                    </div>

                    <ResultFindingMatchControl matches={domainMatches} intel={intel} tr={tr} />
                  </div>
                );
              })}

              {findings.length > visibleFindings && (
                <div className="pt-1">
                  <button
                    type="button"
                    onClick={() => setVisibleFindings((n) => n + ROWS_PER_BATCH)}
                    className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-bold text-slate-800 dark:text-slate-100 hover:border-slate-900 cursor-pointer"
                  >
                    {tr(
                      `Afficher ${Math.min(findings.length - visibleFindings, ROWS_PER_BATCH)} résultats supplémentaires (${visibleFindings}/${findings.length})`,
                      `Show ${Math.min(findings.length - visibleFindings, ROWS_PER_BATCH)} more results (${visibleFindings}/${findings.length})`
                    )}
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        {/* SECTION 2: ACCOUNT SCRAPING RESULTS */}
        {agentRuns.length > 0 && (
          <section id="account-scraping-section" className="space-y-4 scroll-mt-24">
            <div>
              <h2 className="text-xl font-black text-slate-900 dark:text-white m-0">
                {tr("2. Résultats du scraping des comptes confirmés", "2. Account Scraping Results")}
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1 mb-0">
                {tr(
                  "Données extraites de vos profils sociaux confirmés et éléments associés.",
                  "Profile details and public activity collected from your confirmed accounts."
                )}
              </p>
            </div>

            <div className="space-y-4">
              {agentRuns.map((run, index) => {
                const details = profileDetailItems(run);
                return (
                  <article
                    key={`${run.source}-${run.platform}-${index}`}
                    className="rounded-3xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-900 p-6 shadow-[4px_4px_0_#0f766e] space-y-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-3">
                      <div className="flex items-center gap-2.5">
                        <span className="text-lg font-black text-slate-900 dark:text-white">{run.platform}</span>
                        <span className="px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-[11px] font-bold text-slate-700 dark:text-slate-200">
                          {runStatuses[run.state]}
                        </span>
                        {run.recordCount !== undefined && (
                          <span className="text-xs font-semibold text-slate-500">
                            · {run.recordCount} {tr("élément(s)", "item(s)")}
                          </span>
                        )}
                      </div>

                      {run.profile && (
                        <div className="flex flex-wrap items-center gap-2">
                          <a
                            href={run.profile}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-300 dark:border-slate-600 text-xs font-bold text-slate-800 dark:text-slate-200 hover:border-slate-900 no-underline"
                          >
                            {tr("Voir le profil", "View profile")}
                            <ExternalLink className="w-3 h-3" />
                          </a>
                          <Link
                            href={`/letters?url=${encodeURIComponent(run.profile)}&domain=${encodeURIComponent(run.platform.toLowerCase() + ".com")}&title=${encodeURIComponent(run.platform)}&platform=${encodeURIComponent(run.platform)}`}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-teal-50 dark:bg-teal-950/50 hover:bg-teal-100 text-[#0f766e] dark:text-teal-300 border border-teal-200 dark:border-teal-800 text-xs font-bold no-underline"
                          >
                            <FileText className="w-3.5 h-3.5" />
                            {tr("Demande suppression / rectification", "Request erasure / rectification")}
                          </Link>
                        </div>
                      )}
                    </div>

                    {run.platform === "Instagram" && run.message && (
                      <p className="text-xs text-slate-600 dark:text-slate-300 m-0">{run.message}</p>
                    )}

                    <ResultFindingMatchControl
                      matches={intel.getMatchesForDomain(run.platform)}
                      intel={intel}
                      tr={tr}
                    />

                    {details.length > 0 && (
                      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                        {details.map((d, dIdx) => (
                          <div
                            key={`${d.label}-${dIdx}`}
                            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/60 px-3.5 py-2.5"
                          >
                            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                              {d.label}
                            </div>
                            <div className="text-xs font-semibold text-slate-900 dark:text-white mt-0.5 break-words whitespace-pre-wrap">
                              {String(d.value)}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {run.platform === "LinkedIn" && !run.records?.length && (
                      <p className="text-xs text-slate-500 m-0">
                        {tr("Les détails du profil LinkedIn sont indisponibles.", "LinkedIn profile details are unavailable.")}
                      </p>
                    )}

                    {run.instagramPosts?.length ? (
                      <CollapsibleRunBlock title={tr("Publications Instagram", "Instagram posts")} count={run.instagramPosts.length}>
                        <div className="overflow-x-auto">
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
                        </div>
                      </CollapsibleRunBlock>
                    ) : null}

                    {run.linkedinInteractions?.length ? (
                      <CollapsibleRunBlock title={tr("Interactions LinkedIn", "LinkedIn interactions")} count={run.linkedinInteractions.length}>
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
                      </CollapsibleRunBlock>
                    ) : null}

                    {run.linkedinPostComments?.length ? (
                      <CollapsibleRunBlock title={tr("Commentaires LinkedIn", "Comments on LinkedIn posts")} count={run.linkedinPostComments.length}>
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
                                  <p className="m-0 mt-1">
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
                      </CollapsibleRunBlock>
                    ) : null}

                    {run.facebookPreviews && (
                      <CollapsibleRunBlock
                        title={tr("Aperçus Facebook indexés sur Google", "Facebook previews from Google")}
                        count={run.facebookPreviews.length}
                      >
                        <FacebookSearchSummary run={run} tr={tr} />
                        {run.facebookPreviews.length > 0 && (
                          <div className="overflow-x-auto">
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
                          </div>
                        )}
                      </CollapsibleRunBlock>
                    )}
                  </article>
                );
              })}
            </div>
          </section>
        )}

        {/* SECTION 3: SCORING, ACTIONS, PERSONA & RELATIONSHIP GRAPH */}
        <ResultsIntelligencePanel intel={intel} tr={tr} />

        {/* SECTION 4: PASSAGE À L'ACTION */}
        <section className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#c7f241] space-y-4">
          <div className="space-y-1">
            <div className="text-xs font-bold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
              {tr("Passage à l'action (Parcours en 2 étapes)", "Take Action (2-Step Workflow)")}
            </div>
            <h2 className="text-xl font-extrabold text-slate-900 dark:text-white m-0">
              {tr("Agir sur vos résultats d'exposition", "Act on your exposure results")}
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300 m-0">
              {tr(
                "1. Contactez d'abord le responsable du site ou de la page par email (Lettres RGPD) pour demander la suppression ou modification. 2. En l'absence de réponse sous 30 jours (ou en cas d'usurpation/fraude urgente), saisissez les organismes officiels.",
                "1. First email the website or page controller (GDPR Letters) to request erasure or rectification. 2. If unanswered after 30 days (or for urgent abuse/impersonation), escalate to official authorities."
              )}
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link
              href="/letters"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#0f1722] dark:bg-teal-500 hover:bg-[#0f766e] text-white dark:text-slate-950 text-xs font-bold transition-colors no-underline"
            >
              <FileText className="w-4 h-4" />
              {tr("Étape 1 : Contacter le site (Lettres RGPD)", "Step 1: Contact site (GDPR Letters)")}
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link
              href="/reports"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border-2 border-slate-900 bg-[#c7f241] hover:bg-lime-300 text-slate-950 text-xs font-bold transition-colors no-underline"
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
