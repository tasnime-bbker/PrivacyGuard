"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Eye,
  Lock,
  Network,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UserCheck,
  XCircle,
} from "lucide-react";
import {
  ErreurApi,
  actionFaite,
  decider,
  etatAnalyse,
  fiche as chargerFiche,
  lancerAnalyse,
  risque as chargerRisque,
  simuler,
  trouvailles as chargerTrouvailles,
} from "@/api/analyse";
import type {
  Attribut,
  Categorie,
  CodeAction,
  Decision,
  Effort,
  EtatAnalyse,
  Evaluation,
  Fiche,
  Niveau,
  Risque,
  ScenarioAttaque,
  ScenarioRisque,
  Trouvaille,
} from "@/api/analyseTypes";
import { GrapheFiche, liensDeLaFiche } from "@/components/espace/GrapheFiche";
import { nomSite } from "@/components/espace/format";
import { libelle } from "@/components/espace/libelles";

type Translator = (fr: string, en: string) => string;

const POLL_INTERVAL_MS = 1800;

function normalizeHost(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, "")
    .split("/")[0]
    .replace(/^(www|m|fr|en|web|l)\./, "");
}

export interface ResultsIntelligenceState {
  sessionId: string | null;
  etat: EtatAnalyse | null;
  trouvailles: Trouvaille[];
  risque: Risque | null;
  fiche: Fiche | null;
  needsConfirmation: boolean;
  loading: boolean;
  busyFindingId: string | null;
  busyActionRank: number | null;
  error: string;
  actionFeedback: string;
  simulationPreview: { rank: number; newScore: number } | null;
  relancerAnalyse: () => Promise<void>;
  deciderTrouvaille: (findingId: string, decision: Decision) => Promise<void>;
  simulerAction: (rank: number) => Promise<void>;
  marquerActionFaite: (rank: number) => Promise<void>;
  getMatchesForDomain: (domainOrPlatform: string) => Trouvaille[];
  getPointsForFinding: (findingId: string) => number;
}

export function useResultsIntelligence(
  sessionId: string | null,
  scanReady: boolean,
  tr: Translator
): ResultsIntelligenceState {
  const [etat, setEtat] = useState<EtatAnalyse | null>(null);
  const [trouvailles, setTrouvailles] = useState<Trouvaille[]>([]);
  const [risque, setRisque] = useState<Risque | null>(null);
  const [fiche, setFiche] = useState<Fiche | null>(null);
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busyFindingId, setBusyFindingId] = useState<string | null>(null);
  const [busyActionRank, setBusyActionRank] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [actionFeedback, setActionFeedback] = useState("");
  const [simulationPreview, setSimulationPreview] = useState<{ rank: number; newScore: number } | null>(null);
  const autoLaunchedRef = useRef<string | null>(null);
  const trRef = useRef(tr);
  trRef.current = tr;

  const loadDerivedData = useCallback(async (sid: string) => {
    const [liste, evalRisque] = await Promise.all([
      chargerTrouvailles(sid),
      chargerRisque(sid),
    ]);
    setTrouvailles(liste);
    setRisque(evalRisque);

    try {
      const f = await chargerFiche(sid);
      setFiche(f);
      setNeedsConfirmation(false);
    } catch (err) {
      if (err instanceof ErreurApi && err.code === "AUCUNE_CONFIRMATION") {
        setFiche(null);
        setNeedsConfirmation(true);
      } else {
        throw err;
      }
    }
  }, []);

  const syncAnalyse = useCallback(
    async (sid: string, forceLaunch = false) => {
      setLoading(true);
      setError("");
      try {
        let current = await etatAnalyse(sid);
        if (forceLaunch || (current.etat === "non_lancee" && autoLaunchedRef.current !== sid)) {
          autoLaunchedRef.current = sid;
          current = await lancerAnalyse(sid);
        }
        setEtat(current);
        if (current.etat === "terminee") {
          await loadDerivedData(sid);
        } else if (current.etat === "echouee") {
          setError(
            current.erreur ||
              trRef.current(
                "L'analyse de risque automatique n'a pas pu aboutir.",
                "Automatic risk analysis could not complete."
              )
          );
        }
      } catch (err) {
        if (err instanceof ErreurApi) {
          setError(err.message);
        } else {
          setError(
            trRef.current(
              "Impossible de charger le score de risque.",
              "Could not load exposure intelligence."
            )
          );
        }
      } finally {
        setLoading(false);
      }
    },
    [loadDerivedData]
  );

  useEffect(() => {
    if (!sessionId || !scanReady) return;
    void syncAnalyse(sessionId, false);
  }, [sessionId, scanReady, syncAnalyse]);

  useEffect(() => {
    if (!sessionId || etat?.etat !== "en_cours") return;
    const timer = window.setInterval(async () => {
      try {
        const next = await etatAnalyse(sessionId);
        setEtat(next);
        if (next.etat === "terminee") {
          await loadDerivedData(sessionId);
        } else if (next.etat === "echouee") {
          setError(
            next.erreur ||
              trRef.current(
                "L'analyse de risque a échoué.",
                "Risk analysis failed."
              )
          );
        }
      } catch {
        // Ignore transient poll error
      }
    }, POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [sessionId, etat?.etat, loadDerivedData]);

  const relancerAnalyse = useCallback(async () => {
    if (!sessionId) return;
    autoLaunchedRef.current = sessionId;
    await syncAnalyse(sessionId, true);
  }, [sessionId, syncAnalyse]);

  const deciderTrouvaille = useCallback(
    async (findingId: string, decision: Decision) => {
      if (!sessionId) return;
      setBusyFindingId(findingId);
      setError("");
      try {
        await decider(sessionId, findingId, decision);
        setSimulationPreview(null);
        await loadDerivedData(sessionId);
      } catch (err) {
        setError(
          err instanceof ErreurApi
            ? err.message
            : trRef.current("Décision impossible à enregistrer.", "Could not save verification decision.")
        );
      } finally {
        setBusyFindingId(null);
      }
    },
    [sessionId, loadDerivedData]
  );

  const simulerAction = useCallback(
    async (rank: number) => {
      if (!sessionId) return;
      setBusyActionRank(rank);
      setError("");
      try {
        const preview: Evaluation = await simuler(sessionId, [rank]);
        setSimulationPreview({ rank, newScore: preview.score });
      } catch (err) {
        setError(
          err instanceof ErreurApi
            ? err.message
            : trRef.current("Simulation impossible.", "Simulation failed.")
        );
      } finally {
        setBusyActionRank(null);
      }
    },
    [sessionId]
  );

  const marquerActionFaite = useCallback(
    async (rank: number) => {
      if (!sessionId) return;
      setBusyActionRank(rank);
      setError("");
      setActionFeedback("");
      try {
        const updated = await actionFaite(sessionId, rank);
        setRisque(updated);
        setSimulationPreview(null);
        setActionFeedback(
          trRef.current(
            `Action enregistrée. Nouveau score : ${updated.evaluation.score}/100.`,
            `Action recorded. Updated score: ${updated.evaluation.score}/100.`
          )
        );
      } catch (err) {
        setError(
          err instanceof ErreurApi
            ? err.message
            : trRef.current("Impossible de valider cette action.", "Could not mark action completed.")
        );
      } finally {
        setBusyActionRank(null);
      }
    },
    [sessionId]
  );

  const pointsByFinding = useMemo(() => {
    const map = new Map<string, number>();
    for (const c of risque?.evaluation.contributions ?? []) {
      map.set(c.trouvaille, (map.get(c.trouvaille) ?? 0) + c.points);
    }
    return map;
  }, [risque]);

  const getPointsForFinding = useCallback(
    (findingId: string) => pointsByFinding.get(findingId) ?? 0,
    [pointsByFinding]
  );

  const getMatchesForDomain = useCallback(
    (domainOrPlatform: string) => {
      const target = normalizeHost(domainOrPlatform);
      if (!target) return [];
      return trouvailles.filter((t) => {
        const host = normalizeHost(t.domaine);
        return host === target || host.includes(target) || target.includes(host);
      });
    },
    [trouvailles]
  );

  return {
    sessionId,
    etat,
    trouvailles,
    risque,
    fiche,
    needsConfirmation,
    loading,
    busyFindingId,
    busyActionRank,
    error,
    actionFeedback,
    simulationPreview,
    relancerAnalyse,
    deciderTrouvaille,
    simulerAction,
    marquerActionFaite,
    getMatchesForDomain,
    getPointsForFinding,
  };
}

function levelBadgeStyle(level: Niveau): string {
  switch (level) {
    case "critical":
      return "bg-rose-100 text-rose-800 border-rose-300 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-700";
    case "high":
      return "bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-700";
    case "medium":
      return "bg-sky-100 text-sky-800 border-sky-300 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-700";
    default:
      return "bg-emerald-100 text-emerald-800 border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-700";
  }
}

function levelLabel(level: Niveau, tr: Translator): string {
  switch (level) {
    case "critical":
      return tr("Critique", "Critical");
    case "high":
      return tr("Élevé", "High");
    case "medium":
      return tr("Moyen", "Medium");
    default:
      return tr("Faible", "Low");
  }
}

function categoryLabel(cat: Categorie, tr: Translator): string {
  const en: Record<Categorie, string> = {
    contact: "Contact details",
    identity: "Identity",
    photo: "Photo",
    old_account: "Old account",
    leaked_password: "Leaked password",
    other: "Other",
  };
  return tr(libelle("categorie", cat), en[cat] ?? cat);
}

function scenarioRiskLabel(s: ScenarioRisque, tr: Translator): string {
  const en: Record<ScenarioRisque, string> = {
    usurpation: "Identity Impersonation",
    phishing_cible: "Targeted Phishing",
    harcelement: "Harassment",
    reputation: "Reputation Impact",
    fraude_financiere: "Financial Fraud",
  };
  return tr(libelle("scenarioRisque", s), en[s] ?? s);
}

function actionLabel(code: CodeAction, tr: Translator): string {
  const en: Record<CodeAction, string> = {
    changer_mot_de_passe: "Change compromised password",
    demander_dereferencement: "Request search de-indexing",
    supprimer_compte: "Close / delete old account",
    demander_effacement: "Request GDPR erasure",
  };
  return tr(libelle("action", code), en[code] ?? code);
}

function effortLabel(effort: Effort, tr: Translator): string {
  const en: Record<Effort, string> = {
    faible: "Quick",
    moyen: "Moderate",
    eleve: "Extended",
  };
  return tr(libelle("effort", effort), en[effort] ?? effort);
}

function attributeLabel(attr: Attribut, tr: Translator): string {
  const en: Record<Attribut, string> = {
    nom: "Name",
    email: "Email",
    telephone: "Phone",
    pseudo: "Username / Handle",
    ville: "City",
    employeur: "Employer",
    etablissement: "School / University",
    centre_interet: "Interest",
    service_utilise: "Platform / Service",
  };
  return tr(libelle("attribut", attr), en[attr] ?? attr);
}

function attackScenarioLabel(code: ScenarioAttaque, tr: Translator): string {
  const en: Record<ScenarioAttaque, string> = {
    usurpation_identite: "Identity Impersonation",
    hameconnage_cible: "Spear Phishing",
    reinitialisation_compte: "Account Reset Abuse",
    harcelement: "Doxing & Harassment",
  };
  return tr(libelle("scenarioAttaque", code), en[code] ?? code);
}

function protectionAdvice(code: ScenarioAttaque, tr: Translator): string {
  const fr: Record<ScenarioAttaque, string> = {
    usurpation_identite: "Rendez vos profils privés et signalez tout faux compte à votre nom.",
    hameconnage_cible: "Méfiez-vous des messages qui vous connaissent trop bien et entraînez-vous à les repérer.",
    reinitialisation_compte: "Utilisez un mot de passe différent par compte et activez la double authentification.",
    harcelement: "Limitez ce qui est public, bloquez et signalez les comptes qui vous importunent.",
  };
  const en: Record<ScenarioAttaque, string> = {
    usurpation_identite: "Make public profiles private and report any lookalike accounts using your name.",
    hameconnage_cible: "Stay cautious with messages referencing personal details and drill in Privacy Tutor.",
    reinitialisation_compte: "Use unique passwords per service and enable hardware/app two-factor authentication.",
    harcelement: "Restrict public contact handles and block or report abusive accounts immediately.",
  };
  return tr(fr[code], en[code]);
}

/**
 * Inline badge + confirmation buttons shown directly next to each search result row / social profile card.
 */
export function ResultFindingMatchControl({
  matches,
  intel,
  tr,
}: {
  matches: Trouvaille[];
  intel: ResultsIntelligenceState;
  tr: Translator;
}) {
  if (!matches.length) return null;

  return (
    <div className="mt-2 flex flex-col gap-1.5">
      {matches.map((t) => {
        const pts = intel.getPointsForFinding(t.id);
        const busy = intel.busyFindingId === t.id;
        return (
          <div
            key={t.id}
            className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/90 dark:bg-slate-800/70 px-2.5 py-1.5 text-[11px]"
          >
            <span className={`px-1.5 py-0.5 rounded-md border font-bold ${levelBadgeStyle(t.gravite)}`}>
              {levelLabel(t.gravite, tr)}
            </span>
            <span className="font-semibold text-slate-700 dark:text-slate-200">
              {categoryLabel(t.categorie, tr)}
            </span>
            {pts > 0 && (
              <span className="px-1.5 py-0.5 rounded-md bg-slate-900 text-[#c7f241] font-mono font-bold">
                +{pts} pts
              </span>
            )}
            {t.nomSeul && (
              <span className="text-amber-700 dark:text-amber-300 font-medium">
                · {tr("Homonyme possible", "Name-only match")}
              </span>
            )}

            <div className="ml-auto flex items-center gap-1">
              <button
                type="button"
                disabled={busy}
                onClick={() => void intel.deciderTrouvaille(t.id, "moi")}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border text-[11px] font-bold transition-colors cursor-pointer ${
                  t.statut === "confirmed"
                    ? "bg-[#0f766e] text-white border-[#0f766e]"
                    : "bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600 hover:border-[#0f766e]"
                }`}
              >
                <CheckCircle2 className="w-3 h-3" />
                {tr("C'est moi", "It's me")}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void intel.deciderTrouvaille(t.id, "pas_moi")}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border text-[11px] font-bold transition-colors cursor-pointer ${
                  t.statut === "rejected"
                    ? "bg-rose-600 text-white border-rose-600"
                    : "bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-300 dark:border-slate-600 hover:border-rose-500"
                }`}
              >
                <XCircle className="w-3 h-3" />
                {tr("Pas moi", "Not me")}
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/**
 * Embedded Risk Score, Findings Attribution, Ranked Actions, and Persona & Relationship Graph for `/results`.
 */
export function ResultsIntelligencePanel({
  intel,
  tr,
}: {
  intel: ResultsIntelligenceState;
  tr: Translator;
}) {
  const [selectedScenario, setSelectedScenario] = useState<ScenarioAttaque | null>(null);
  const [showAllFindings, setShowAllFindings] = useState(true);

  const confirmedCount = intel.trouvailles.filter((t) => t.statut === "confirmed").length;
  const toReviewCount = intel.trouvailles.filter((t) => t.statut === "to_review" || t.statut === "new").length;
  const rejectedCount = intel.trouvailles.filter((t) => t.statut === "rejected").length;

  useEffect(() => {
    if (!intel.fiche?.scenarios.length) {
      setSelectedScenario(null);
      return;
    }
    setSelectedScenario((prev) =>
      prev && intel.fiche?.scenarios.some((s) => s.code === prev)
        ? prev
        : intel.fiche?.scenarios[0]?.code ?? null
    );
  }, [intel.fiche]);

  if (!intel.sessionId) return null;

  const isRunning = intel.etat?.etat === "en_cours";
  const pct =
    intel.etat && intel.etat.total > 0
      ? Math.min(100, Math.round((intel.etat.faits / intel.etat.total) * 100))
      : 0;

  const evalData = intel.risque?.evaluation;
  const sortedActions = [...(evalData?.actions ?? [])].sort((a, b) => a.rang - b.rang);
  const doneActions = intel.risque?.actionsFaites ?? [];
  const activeScenario = intel.fiche?.scenarios.find((s) => s.code === selectedScenario) ?? intel.fiche?.scenarios[0];
  const graphLinks = intel.fiche ? liensDeLaFiche(intel.fiche) : [];

  return (
    <div className="space-y-6 mt-8">
      {/* HEADER + PIPELINE STATUS */}
      <section id="exposure-score" className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#0f766e] space-y-5 scroll-mt-24">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
              <Activity className="w-3.5 h-3.5" />
              {tr("Score d'exposition & Fiche Persona", "Exposure Scoring & Persona Intelligence")}
            </div>
            <h2 className="text-xl font-black text-slate-900 dark:text-white m-0">
              {tr("Analyse de risque & ce qu'un attaquant peut déduire", "Risk Score & Attacker Deduction View")}
            </h2>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 m-0">
              {tr(
                "Confirmez chaque résultat ci-dessus (« C'est moi » / « Pas moi ») pour recalculer votre score de risque et générer votre fiche persona strictement sur vos éléments confirmés.",
                "Verify each finding above ('It's me' / 'Not me') to dynamically update your exposure risk score and build your Persona sheet strictly from verified findings."
              )}
            </p>
          </div>

          <button
            type="button"
            disabled={intel.loading || isRunning}
            onClick={() => void intel.relancerAnalyse()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-bold text-slate-900 dark:text-white cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${intel.loading || isRunning ? "animate-spin" : ""}`} />
            {tr("Actualiser l'analyse", "Refresh analysis")}
          </button>
        </div>

        {isRunning && (
          <div className="rounded-2xl border border-teal-200 dark:border-teal-800 bg-teal-50/70 dark:bg-teal-950/30 p-4 space-y-2">
            <div className="flex items-center justify-between text-xs font-bold text-[#0f766e] dark:text-teal-300">
              <span>{tr("Masquage PII, résolution d'entités et calcul du score en cours…", "Masking PII, resolving entities, and scoring exposure…")}</span>
              <span>
                {intel.etat?.faits ?? 0} / {intel.etat?.total ?? 0} ({pct}%)
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-teal-100 dark:bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-[#0f766e] dark:bg-teal-400 transition-all duration-300"
                style={{ width: `${Math.max(8, pct)}%` }}
              />
            </div>
          </div>
        )}

        {intel.error && (
          <div className="rounded-2xl border border-amber-300 bg-amber-50 dark:bg-amber-950/40 dark:border-amber-700 px-4 py-3 text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{intel.error}</span>
          </div>
        )}

        {/* MASKED FINDINGS VERIFICATION SUMMARY */}
        {intel.trouvailles.length > 0 && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 px-4 py-3">
              <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
                <span className="text-slate-900 dark:text-white">
                  {intel.trouvailles.length} {tr("éléments analysés (données masquées)", "masked findings analyzed")}
                </span>
                <span className="px-2 py-0.5 rounded-lg bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 font-bold">
                  {confirmedCount} {tr("confirmé(s)", "confirmed")}
                </span>
                {toReviewCount > 0 && (
                  <span className="px-2 py-0.5 rounded-lg bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 font-bold">
                    {toReviewCount} {tr("à vérifier", "to verify")}
                  </span>
                )}
                {rejectedCount > 0 && (
                  <span className="px-2 py-0.5 rounded-lg bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200 font-bold">
                    {rejectedCount} {tr("écarté(s)", "excluded")}
                  </span>
                )}
              </div>

              <button
                type="button"
                onClick={() => setShowAllFindings((v) => !v)}
                className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0f766e] dark:text-teal-400 hover:underline cursor-pointer"
              >
                <Eye className="w-3.5 h-3.5" />
                {showAllFindings
                  ? tr("Masquer le détail des éléments", "Hide masked findings list")
                  : tr("Vérifier tous les éléments masqués", "Verify all masked findings")}
              </button>
            </div>

            {showAllFindings && (
              <div className="grid md:grid-cols-2 gap-3">
                {intel.trouvailles.map((t) => {
                  const pts = intel.getPointsForFinding(t.id);
                  const busy = intel.busyFindingId === t.id;
                  return (
                    <div
                      key={t.id}
                      className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950/60 p-3.5 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-extrabold text-slate-900 dark:text-white">
                          {nomSite(t.domaine)} · {categoryLabel(t.categorie, tr)}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <span className={`px-2 py-0.5 rounded-md border text-[11px] font-bold ${levelBadgeStyle(t.gravite)}`}>
                            {levelLabel(t.gravite, tr)}
                          </span>
                          {pts > 0 && (
                            <span className="px-2 py-0.5 rounded-md bg-slate-900 text-[#c7f241] font-mono text-[11px] font-bold">
                              +{pts} pts
                            </span>
                          )}
                        </div>
                      </div>
                      <p className="text-xs text-slate-600 dark:text-slate-300 m-0 break-words">
                        {t.extrait || tr("Extrait masqué indisponible.", "Masked excerpt unavailable.")}
                      </p>
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <span className="text-[11px] text-slate-500">
                          {t.nomSeul
                            ? tr("Correspondance sur le nom uniquement", "Name-only match (verify homonym)")
                            : tr("Correspondance identifiée", "Matched identifier")}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void intel.deciderTrouvaille(t.id, "moi")}
                            className={`px-2.5 py-1 rounded-lg text-xs font-bold border cursor-pointer ${
                              t.statut === "confirmed"
                                ? "bg-[#0f766e] text-white border-[#0f766e]"
                                : "bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600"
                            }`}
                          >
                            {tr("C'est moi", "It's me")}
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void intel.deciderTrouvaille(t.id, "pas_moi")}
                            className={`px-2.5 py-1 rounded-lg text-xs font-bold border cursor-pointer ${
                              t.statut === "rejected"
                                ? "bg-rose-600 text-white border-rose-600"
                                : "bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600"
                            }`}
                          >
                            {tr("Pas moi", "Not me")}
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* GLOBAL SCORE + 5 SCENARIOS + RANKED ACTIONS */}
        {evalData && (
          <div className="grid lg:grid-cols-12 gap-5 pt-1">
            {/* Score Gauge + 5 Scenarios */}
            <div className="lg:col-span-5 rounded-2xl border-2 border-slate-900 dark:border-slate-700 bg-slate-50 dark:bg-slate-950/60 p-5 space-y-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    {tr("Score d'exposition global", "Overall Exposure Score")}
                  </div>
                  <div className="flex items-baseline gap-2 mt-1">
                    <span className="text-4xl font-black text-slate-900 dark:text-white">{evalData.score}</span>
                    <span className="text-sm font-bold text-slate-500">/ 100</span>
                  </div>
                </div>
                <span className={`px-3 py-1 rounded-xl border text-xs font-extrabold ${levelBadgeStyle(evalData.niveau)}`}>
                  {levelLabel(evalData.niveau, tr)}
                </span>
              </div>

              <div className="h-3 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                <div
                  className={`h-full transition-all duration-500 ${
                    evalData.score >= 70
                      ? "bg-rose-600"
                      : evalData.score >= 45
                        ? "bg-amber-500"
                        : "bg-[#0f766e]"
                  }`}
                  style={{ width: `${Math.max(4, Math.min(100, evalData.score))}%` }}
                />
              </div>

              <div className="space-y-2.5 pt-2">
                <div className="text-xs font-extrabold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                  {tr("Détail sur 5 scénarios d'attaque", "5-Scenario Breakdown")}
                </div>
                {evalData.scenarios.map((sc) => (
                  <div key={sc.scenario} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-800 dark:text-slate-200">
                        {scenarioRiskLabel(sc.scenario, tr)}
                      </span>
                      <span className="font-mono font-bold text-slate-700 dark:text-slate-300">
                        {sc.score}/100 · {levelLabel(sc.niveau, tr)}
                      </span>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full ${
                          sc.score >= 70 ? "bg-rose-500" : sc.score >= 45 ? "bg-amber-500" : "bg-[#0f766e]"
                        }`}
                        style={{ width: `${Math.max(3, Math.min(100, sc.score))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Ranked Remediation Actions */}
            <div className="lg:col-span-7 rounded-2xl border-2 border-slate-900 dark:border-slate-700 bg-white dark:bg-slate-950/60 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
                    {tr("Plan de réduction du risque", "Ranked Risk-Reduction Plan")}
                  </div>
                  <h3 className="text-base font-extrabold text-slate-900 dark:text-white m-0">
                    {tr("Actions prioritaires liées aux résultats", "Priority Actions Linked to Results")}
                  </h3>
                </div>
                {intel.simulationPreview && (
                  <span className="px-2.5 py-1 rounded-xl bg-[#c7f241] text-slate-950 text-xs font-extrabold border border-slate-900">
                    {tr(
                      `Simulation : score estimé ${intel.simulationPreview.newScore}/100`,
                      `Simulated: ${intel.simulationPreview.newScore}/100`
                    )}
                  </span>
                )}
              </div>

              {intel.actionFeedback && (
                <div className="rounded-xl border border-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 dark:border-emerald-700 px-3 py-2 text-xs font-semibold text-emerald-800 dark:text-emerald-200">
                  {intel.actionFeedback}
                </div>
              )}

              {sortedActions.length === 0 ? (
                <p className="text-xs text-slate-600 dark:text-slate-300 m-0">
                  {doneActions.length > 0
                    ? tr(
                        "Toutes les actions prioritaires recommandées ont été marquées comme effectuées.",
                        "All recommended priority actions have been completed."
                      )
                    : tr(
                        "Aucune action urgente détectée sur vos résultats confirmés.",
                        "No urgent remediation actions required for your confirmed results."
                      )}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {sortedActions.slice(0, 6).map((act) => {
                    const busy = intel.busyActionRank === act.rang;
                    return (
                      <div
                        key={act.rang}
                        className="rounded-xl border border-slate-200 dark:border-slate-700 p-3 flex flex-wrap items-center justify-between gap-3 bg-slate-50/70 dark:bg-slate-900/60"
                      >
                        <div className="space-y-0.5 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="px-2 py-0.5 rounded-md bg-slate-900 text-white font-mono text-[11px] font-bold">
                              #{act.rang}
                            </span>
                            <span className="text-xs sm:text-sm font-bold text-slate-900 dark:text-white">
                              {actionLabel(act.code, tr)}
                            </span>
                            <span className="text-[11px] px-2 py-0.5 rounded-md bg-emerald-100 text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300 font-bold">
                              -{act.gain} pts
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400">
                            {tr("Effort", "Effort")}: {effortLabel(act.effort, tr)} · {act.trouvailles.length}{" "}
                            {tr("résultat(s) concerné(s)", "linked finding(s)")}
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void intel.simulerAction(act.rang)}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-xs font-bold text-slate-700 dark:text-slate-200 hover:border-slate-900 cursor-pointer"
                          >
                            {tr("Simuler", "Simulate")}
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void intel.marquerActionFaite(act.rang)}
                            className="px-2.5 py-1.5 rounded-lg bg-[#0f766e] hover:bg-teal-800 text-white text-xs font-bold cursor-pointer"
                          >
                            {tr("Fait", "Mark done")}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {doneActions.length > 0 && (
                <div className="pt-2 border-t border-slate-100 dark:border-slate-800 text-[11px] text-emerald-700 dark:text-emerald-300 font-semibold flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4" />
                  {doneActions.length}{" "}
                  {tr("action(s) déjà effectuée(s) et intégrée(s) au score.", "action(s) already completed and reflected in score.")}
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      {/* PERSONA & RELATIONSHIP GRAPH (STRICTLY CONFIRMED FINDINGS OF VERIFIED USER) */}
      <section id="persona-graph" className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#0f1722] space-y-5 scroll-mt-24">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
              <Network className="w-3.5 h-3.5" />
              {tr("Persona & Graphe Relationnel", "Persona & Relationship Graph")}
            </div>
            <h2 className="text-xl font-black text-slate-900 dark:text-white m-0">
              {tr("Ce qu'un attaquant pourrait déduire de vous", "What an Attacker Could Deduce About You")}
            </h2>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 m-0">
              {tr(
                "Fiche structurée et explicable, strictement limitée aux résultats confirmés de l'utilisateur vérifié.",
                "Structured, explainable 'what an attacker could deduce' sheet, strictly limited to confirmed findings of the verified user."
              )}
            </p>
          </div>

          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-700 text-xs font-bold text-emerald-800 dark:text-emerald-300">
            <Lock className="w-3.5 h-3.5" />
            {tr("Données confirmées uniquement", "Verified user findings only")}
          </span>
        </div>

        {intel.needsConfirmation || !intel.fiche ? (
          <div className="rounded-2xl border-2 border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950/50 p-6 text-center space-y-2">
            <UserCheck className="w-7 h-7 mx-auto text-[#0f766e] dark:text-teal-400" />
            <div className="text-sm font-extrabold text-slate-900 dark:text-white">
              {tr(
                "Aucune donnée confirmée pour le moment",
                "No verified user findings confirmed yet"
              )}
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300 max-w-xl mx-auto m-0">
              {tr(
                "Cliquez sur « C'est moi » sur au moins un résultat ci-dessus pour générer la fiche Persona, le graphe de relations et les scénarios d'exploitation — sans jamais inclure d'homonymes ou de profils non vérifiés.",
                "Click 'It's me' on at least one result above to generate your Persona sheet, relationship graph, and deduction scenarios—strictly excluding homonyms and unverified profiles."
              )}
            </p>
          </div>
        ) : (
          <div className="space-y-5">
            {intel.fiche.trouvaillesEcartees > 0 && (
              <div className="rounded-xl bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 px-3.5 py-2 text-xs text-slate-700 dark:text-slate-200 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#0f766e] dark:text-teal-400 shrink-0" />
                <span>
                  {tr(
                    `${intel.fiche.trouvaillesEcartees} élément(s) sensible(s) ou non vérifié(s) ont été strictement écartés de cette fiche.`,
                    `${intel.fiche.trouvaillesEcartees} sensitive or unverified item(s) were strictly excluded from this sheet.`
                  )}
                </span>
              </div>
            )}

            {/* Structured attributes / tokens / interests / services */}
            <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 bg-slate-50/70 dark:bg-slate-950/60 space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {tr("Identifiants exposés (masqués)", "Exposed Identifiers (Masked)")}
                </div>
                <div className="text-xs font-semibold text-slate-900 dark:text-white flex flex-wrap gap-1.5">
                  {intel.fiche.jetons.length ? (
                    intel.fiche.jetons.map((j) => (
                      <span
                        key={j}
                        className="px-2 py-0.5 rounded-md bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 font-mono text-[11px]"
                      >
                        {j}
                      </span>
                    ))
                  ) : (
                    <span className="text-slate-500">{tr("Aucun jeton identifié", "No tokens exposed")}</span>
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 bg-slate-50/70 dark:bg-slate-950/60 space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {tr("Attributs confirmés", "Confirmed Attributes")}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {intel.fiche.attributs.length ? (
                    intel.fiche.attributs.map((a, idx) => (
                      <span
                        key={`${a.type}-${idx}`}
                        className="px-2 py-0.5 rounded-md bg-teal-50 dark:bg-teal-950/60 text-[#0f766e] dark:text-teal-300 border border-teal-200 dark:border-teal-800 text-[11px] font-bold"
                      >
                        {attributeLabel(a.type, tr)} ({Math.round(a.confiance * 100)}%)
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">{tr("Aucun attribut confirmé", "None")}</span>
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 bg-slate-50/70 dark:bg-slate-950/60 space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {tr("Services & Intérêts déduits", "Inferred Services & Interests")}
                </div>
                <div className="text-xs text-slate-800 dark:text-slate-200 space-y-1">
                  {intel.fiche.services.length > 0 && (
                    <div>
                      <strong>{tr("Services:", "Services:")}</strong>{" "}
                      {intel.fiche.services.map((s) => libelle("service", s)).join(", ")}
                    </div>
                  )}
                  {intel.fiche.centresInteret.length > 0 && (
                    <div>
                      <strong>{tr("Intérêts:", "Interests:")}</strong>{" "}
                      {intel.fiche.centresInteret.map((c) => libelle("interet", c)).join(", ")}
                    </div>
                  )}
                  {intel.fiche.services.length === 0 && intel.fiche.centresInteret.length === 0 && (
                    <span className="text-slate-500">{tr("Aucun service ou intérêt déduit", "None inferred")}</span>
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 bg-slate-50/70 dark:bg-slate-950/60 space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {tr("Mentions de tiers (compteurs)", "Third-Party Mentions (Counts)")}
                </div>
                <div className="text-xs text-slate-800 dark:text-slate-200 space-y-1">
                  {intel.fiche.relations.length ? (
                    intel.fiche.relations.map((r) => (
                      <div key={r.type}>
                        <strong>{libelle("relation", r.type)}:</strong> {r.mentions}{" "}
                        {tr("mention(s)", "mention(s)")}
                      </div>
                    ))
                  ) : (
                    <span className="text-slate-500">{tr("Aucune relation tierce exposée", "No third-party mentions")}</span>
                  )}
                </div>
              </div>
            </div>

            {/* Graph + Explainable Scenarios */}
            <div className="grid lg:grid-cols-12 gap-5">
              {/* Relationship Graph */}
              <div className="lg:col-span-6 rounded-2xl border-2 border-slate-200 dark:border-slate-700 bg-white p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-extrabold text-slate-900 m-0">
                    {tr("Graphe relationnel vérifié", "Verified Relationship Graph")}
                  </h3>
                  <span className="text-[11px] font-semibold text-slate-500">
                    {graphLinks.length} {tr("lien(s) confirmé(s)", "confirmed link(s)")}
                  </span>
                </div>
                {graphLinks.length >= 1 ? (
                  <GrapheFiche fiche={intel.fiche} />
                ) : (
                  <p className="text-xs text-slate-600 m-0 py-8 text-center">
                    {tr(
                      "Confirmez plus d'attributs pour visualiser les connexions entre vos plateformes et données.",
                      "Confirm more attributes across sources to expand the visual relationship graph."
                    )}
                  </p>
                )}
              </div>

              {/* Explainable What an attacker could deduce */}
              <div className="lg:col-span-6 rounded-2xl border-2 border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/60 p-4 space-y-3">
                <div className="flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                  <h3 className="text-sm font-extrabold text-slate-900 dark:text-white m-0">
                    {tr("Scénarios d'exploitation explicables", "Explainable Attacker Deduction Scenarios")}
                  </h3>
                </div>

                {intel.fiche.scenarios.length === 0 ? (
                  <p className="text-xs text-slate-600 dark:text-slate-300 m-0">
                    {tr(
                      "Vos données actuellement confirmées ne forment aucun scénario d'exploitation combiné.",
                      "Your currently confirmed findings do not form any combined exploitation scenario."
                    )}
                  </p>
                ) : (
                  <>
                    <div className="flex flex-wrap gap-2">
                      {intel.fiche.scenarios.map((s) => (
                        <button
                          key={s.code}
                          type="button"
                          onClick={() => setSelectedScenario(s.code)}
                          className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-all cursor-pointer ${
                            activeScenario?.code === s.code
                              ? "bg-slate-900 dark:bg-teal-500 text-white dark:text-slate-950 border-slate-900 dark:border-teal-400"
                              : "bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700"
                          }`}
                        >
                          {attackScenarioLabel(s.code, tr)}
                        </button>
                      ))}
                    </div>

                    {activeScenario && (
                      <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 space-y-3">
                        <div className="flex items-start gap-2">
                          <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                          <div className="space-y-1">
                            <div className="text-xs font-extrabold text-slate-900 dark:text-white">
                              {attackScenarioLabel(activeScenario.code, tr)}
                            </div>
                            <p className="text-xs text-slate-700 dark:text-slate-300 m-0 leading-relaxed">
                              {activeScenario.explication}
                            </p>
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-1.5">
                          {activeScenario.types.map((t) => (
                            <span
                              key={t}
                              className="px-2 py-0.5 rounded-md bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800 text-[11px] font-bold"
                            >
                              {attributeLabel(t, tr)}
                            </span>
                          ))}
                        </div>

                        <div className="rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 p-3 text-xs text-emerald-900 dark:text-emerald-200">
                          <strong>{tr("Protection recommandée : ", "Recommended defense: ")}</strong>
                          {protectionAdvice(activeScenario.code, tr)}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
