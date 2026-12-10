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
  decider,
  etatAnalyse,
  fiche as chargerFiche,
  lancerAnalyse,
  risque as chargerRisque,
  trouvailles as chargerTrouvailles,
} from "@/api/analyse";
import type {
  Attribut,
  Categorie,
  Decision,
  EtatAnalyse,
  Fiche,
  Interet,
  Niveau,
  Risque,
  ScenarioAttaque,
  ScenarioRisque,
  Service,
  Trouvaille,
} from "@/api/analyseTypes";
import { liensDeLaFiche, lignesEtiquette } from "@/components/espace/GrapheFiche";
import { nomSite } from "@/components/espace/format";
import { libelle } from "@/components/espace/libelles";

type Translator = (fr: string, en: string) => string;

const POLL_INTERVAL_MS = 1800;

export interface ResultsIntelligenceState {
  sessionId: string | null;
  etat: EtatAnalyse | null;
  trouvailles: Trouvaille[];
  risque: Risque | null;
  fiche: Fiche | null;
  needsConfirmation: boolean;
  loading: boolean;
  busyFindingId: string | null;
  error: string;
  relancerAnalyse: () => Promise<void>;
  deciderTrouvaille: (findingId: string, decision: Decision) => Promise<void>;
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
  const [error, setError] = useState("");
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
              trRef.current("L'analyse de risque a échoué.", "Risk analysis failed.")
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

  return {
    sessionId,
    etat,
    trouvailles,
    risque,
    fiche,
    needsConfirmation,
    loading,
    busyFindingId,
    error,
    relancerAnalyse,
    deciderTrouvaille,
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

function attributeLabel(attr: Attribut, tr: Translator): string {
  const en: Record<Attribut, string> = {
    nom: "Full Name",
    email: "Email Address",
    telephone: "Phone Number",
    pseudo: "Username / Handle",
    ville: "City / Location",
    employeur: "Employer",
    etablissement: "School / University",
    centre_interet: "Interest",
    service_utilise: "Platform / Service",
  };
  return tr(libelle("attribut", attr), en[attr] ?? attr);
}

function interestLabel(interet: Interet, tr: Translator): string {
  const en: Record<Interet, string> = {
    sport: "Sports",
    musique: "Music",
    cinema_series: "Movies & TV",
    lecture: "Reading",
    jeux_video: "Gaming",
    voyage: "Travel",
    cuisine: "Cooking",
    technologie: "Technology",
    photographie: "Photography",
    art: "Art",
    mode: "Fashion",
    nature: "Nature",
    automobile: "Automotive",
    bricolage: "DIY & Crafts",
    animaux: "Pets & Animals",
  };
  return tr(libelle("interet", interet), en[interet] ?? interet);
}

function serviceLabel(srv: Service, tr: Translator): string {
  const en: Record<Service, string> = {
    reseau_social: "Social Network",
    reseau_professionnel: "Professional Network",
    messagerie: "Messaging",
    depot_code: "Code Repository",
    forum_technique: "Tech Forum",
    commerce_en_ligne: "E-commerce",
    streaming: "Streaming",
    jeu_en_ligne: "Online Gaming",
    annuaire: "Public Directory",
    emploi: "Job Board",
    blog: "Blog",
    partage_photo: "Photo Sharing",
    formation_en_ligne: "Online Learning",
  };
  return tr(libelle("service", srv), en[srv] ?? srv);
}

function attackScenarioLabel(code: ScenarioAttaque, tr: Translator): string {
  const en: Record<ScenarioAttaque, string> = {
    usurpation_identite: "Identity Impersonation",
    hameconnage_cible: "Targeted Spear Phishing",
    reinitialisation_compte: "Account Reset Abuse",
    harcelement: "Doxing & Harassment",
  };
  return tr(libelle("scenarioAttaque", code), en[code] ?? code);
}

function attackScenarioExplanation(code: ScenarioAttaque, fallbackFr: string, tr: Translator): string {
  const en: Record<ScenarioAttaque, string> = {
    usurpation_identite:
      "Your name, contact details, and workplace or city appear together—enough for someone to impersonate you convincingly.",
    hameconnage_cible:
      "Your email or phone appears alongside your employer, school, or services used—allowing an attacker to craft realistic personalized lures.",
    reinitialisation_compte:
      "Common security-question answers (city, school, employer, interests) are exposed alongside an account identifier.",
    harcelement:
      "A direct contact channel and physical/professional location are publicly linked together.",
  };
  return tr(fallbackFr, en[code] ?? fallbackFr);
}

function protectionAdvice(code: ScenarioAttaque, tr: Translator): string {
  const fr: Record<ScenarioAttaque, string> = {
    usurpation_identite: "Rendez vos profils privés et signalez tout faux compte à votre nom.",
    hameconnage_cible: "Méfiez-vous des messages qui vous connaissent trop bien et vérifiez toujours l'expéditeur.",
    reinitialisation_compte: "Utilisez un mot de passe unique par compte et activez la double authentification (2FA).",
    harcelement: "Limitez la visibilité de vos coordonnées publiques et bloquez tout compte abusif.",
  };
  const en: Record<ScenarioAttaque, string> = {
    usurpation_identite: "Set public profiles to private and report any lookalike accounts using your name.",
    hameconnage_cible: "Stay cautious with messages referencing personal details and verify senders via official channels.",
    reinitialisation_compte: "Use unique passwords per service and enable app/hardware two-factor authentication (2FA).",
    harcelement: "Restrict public contact details and immediately block or report abusive accounts.",
  };
  return tr(fr[code], en[code]);
}

function translateNodeLabel(
  noeud: Fiche["graphe"]["noeuds"][number],
  tr: Translator
): string {
  if (noeud.type === "source") return nomSite(noeud.libelle);
  if (noeud.type === "relation") {
    return tr(libelle("relation", noeud.libelle), noeud.libelle);
  }
  if (noeud.type !== "attribut") return noeud.libelle;
  const [rawType, rawDetail] = noeud.libelle.split(":");
  const typeLabel = attributeLabel(rawType as Attribut, tr);
  if (!rawDetail) return typeLabel;
  if (rawType === "centre_interet") {
    return `${typeLabel}: ${interestLabel(rawDetail as Interet, tr)}`;
  }
  if (rawType === "service_utilise") {
    return `${typeLabel}: ${serviceLabel(rawDetail as Service, tr)}`;
  }
  return `${typeLabel}: ${rawDetail}`;
}

/** High-contrast SVG relationship graph with explicit Veridian colors (no CSS var fallbacks to black). */
function VerifiedRelationshipGraphSvg({
  fiche,
  tr,
}: {
  fiche: Fiche;
  tr: Translator;
}) {
  const links = liensDeLaFiche(fiche);
  const sources = [...new Map(links.flatMap((l) => l.sources).map((s) => [s.id, s])).values()];

  const position = (i: number, total: number, radius: number, offset = 0) => {
    const angle = ((i + offset) / Math.max(total, 1)) * 2 * Math.PI - Math.PI / 2;
    return { x: Math.cos(angle) * radius * 1.48, y: Math.sin(angle) * radius };
  };

  const pos = new Map<string, { x: number; y: number }>();
  links.forEach((l, i) => pos.set(l.noeud.id, position(i, links.length, 95)));
  sources.forEach((s, i) => pos.set(s.id, position(i, sources.length, 172, 0.5)));

  const renderNodePill = (text: string, variant: "attribut" | "source" | "relation") => {
    const lines = lignesEtiquette(text, 20);
    const width = Math.max(82, Math.max(...lines.map((l) => l.length)) * 6.8 + 22);
    const height = lines.length * 15 + 14;
    const palette =
      variant === "source"
        ? { fill: "#fef3c7", stroke: "#d97706", textFill: "#78350f" }
        : variant === "relation"
          ? { fill: "#e2e8f0", stroke: "#475569", textFill: "#0f172a" }
          : { fill: "#ccfbf1", stroke: "#0f766e", textFill: "#042f2e" };

    return (
      <>
        <title>{text}</title>
        <rect
          x={-width / 2}
          y={-height / 2}
          width={width}
          height={height}
          rx={12}
          fill={palette.fill}
          stroke={palette.stroke}
          strokeWidth={1.75}
        />
        <text
          textAnchor="middle"
          y={-((lines.length - 1) * 15) / 2 + 4}
          fill={palette.textFill}
          fontSize="12"
          fontWeight="700"
        >
          {lines.map((l, idx) => (
            <tspan key={idx} x={0} dy={idx === 0 ? 0 : 15}>
              {l}
            </tspan>
          ))}
        </text>
      </>
    );
  };

  return (
    <div className="space-y-2.5">
      <svg
        className="w-full h-auto block rounded-xl bg-slate-50 border border-slate-200"
        viewBox="-360 -215 720 430"
        role="img"
        aria-label={tr(
          `Graphe des attributs confirmés (${links.length}) et sources (${sources.length})`,
          `Verified relationship graph showing ${links.length} attributes across ${sources.length} sources`
        )}
      >
        {links.flatMap((l) =>
          l.sources.map((s) => {
            const a = pos.get(l.noeud.id)!;
            const b = pos.get(s.id)!;
            return (
              <line
                key={`${l.noeud.id}-${s.id}`}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke="#94a3b8"
                strokeWidth={1.6}
                strokeDasharray="5 4"
              />
            );
          })
        )}

        {links.map((l) => {
          const p = pos.get(l.noeud.id)!;
          return (
            <line
              key={l.noeud.id}
              x1={0}
              y1={0}
              x2={p.x}
              y2={p.y}
              stroke="#0f766e"
              strokeWidth={2}
              strokeOpacity={0.75}
            />
          );
        })}

        <circle r={34} fill="#0f766e" stroke="#0f1722" strokeWidth={2.5} />
        <text y={5} textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="800">
          {tr("Vous", "You")}
        </text>

        {[...links.map((l) => l.noeud), ...sources].map((node) => {
          const p = pos.get(node.id)!;
          const variant =
            node.type === "source" ? "source" : node.type === "relation" ? "relation" : "attribut";
          return (
            <g key={node.id} transform={`translate(${p.x} ${p.y})`}>
              {renderNodePill(translateNodeLabel(node, tr), variant)}
            </g>
          );
        })}
      </svg>

      <div className="flex flex-wrap items-center gap-3 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-full bg-[#0f766e] inline-block" />
          {tr("Vous (vérifié)", "You (verified)")}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded bg-[#ccfbf1] border border-[#0f766e] inline-block" />
          {tr("Attribut exposé", "Exposed attribute")}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded bg-[#fef3c7] border border-[#d97706] inline-block" />
          {tr("Source publique", "Public source")}
        </span>
      </div>
    </div>
  );
}

/**
 * Embedded Risk Score, Findings Attribution, and Persona & Relationship Graph for `/results`.
 */
export function ResultsIntelligencePanel({
  intel,
  tr,
}: {
  intel: ResultsIntelligenceState;
  tr: Translator;
}) {
  const [showAllFindings, setShowAllFindings] = useState(true);

  const confirmedCount = intel.trouvailles.filter((t) => t.statut === "confirmed").length;
  const toReviewCount = intel.trouvailles.filter((t) => t.statut === "to_review" || t.statut === "new").length;
  const rejectedCount = intel.trouvailles.filter((t) => t.statut === "rejected").length;

  if (!intel.sessionId) return null;

  const isRunning = intel.etat?.etat === "en_cours";
  const pct =
    intel.etat && intel.etat.total > 0
      ? Math.min(100, Math.round((intel.etat.faits / intel.etat.total) * 100))
      : 0;

  const evalData = intel.risque?.evaluation;
  const graphLinks = intel.fiche ? liensDeLaFiche(intel.fiche) : [];

  return (
    <div className="space-y-6 mt-2">
      {/* RISK SCORE & VERIFICATION QUEUE */}
      <section
        id="exposure-score"
        className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#0f766e] space-y-5 scroll-mt-24"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
              <Activity className="w-3.5 h-3.5" />
              {tr("Score de risque & Validation", "Exposure Score & Verification")}
            </div>
            <h2 className="text-xl font-black text-slate-900 dark:text-white m-0">
              {tr("Score d'exposition & validation des correspondances", "Risk Score & Match Confirmation")}
            </h2>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 m-0">
              {tr(
                "Indiquez « C'est moi » ou « Pas moi » pour chaque correspondance détectée afin de recalculer votre score et limiter la fiche Persona à vos données vérifiées.",
                "Choose 'It's me' or 'Not me' for each detected match below to update your score and restrict your Persona sheet strictly to verified findings."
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

        {/* MASKED FINDINGS VERIFICATION LIST (ONE PLACE ONLY — NO DUPLICATES) */}
        {intel.trouvailles.length > 0 && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 px-4 py-3">
              <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
                <span className="text-slate-900 dark:text-white">
                  {intel.trouvailles.length} {tr("correspondance(s) analysée(s)", "analyzed match(es)")}
                </span>
                <span className="px-2 py-0.5 rounded-lg bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 font-bold">
                  {confirmedCount} {tr("confirmée(s)", "confirmed")}
                </span>
                {toReviewCount > 0 && (
                  <span className="px-2 py-0.5 rounded-lg bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 font-bold">
                    {toReviewCount} {tr("à vérifier", "to verify")}
                  </span>
                )}
                {rejectedCount > 0 && (
                  <span className="px-2 py-0.5 rounded-lg bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200 font-bold">
                    {rejectedCount} {tr("écartée(s)", "excluded")}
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
                  ? tr("Masquer la liste de validation", "Hide verification list")
                  : tr("Afficher la liste de validation", "Show verification list")}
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
                        {t.extrait || tr("Aperçu masqué indisponible.", "Masked snippet unavailable.")}
                      </p>
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <span className="text-[11px] text-slate-500">
                          {t.nomSeul
                            ? tr("Correspondance sur le nom uniquement", "Name-only match (verify homonym)")
                            : tr("Correspondance directe", "Direct match")}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void intel.deciderTrouvaille(t.id, "moi")}
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-bold border cursor-pointer transition-colors ${
                              t.statut === "confirmed"
                                ? "bg-[#0f766e] text-white border-[#0f766e]"
                                : "bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600 hover:border-[#0f766e]"
                            }`}
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            {tr("C'est moi", "It's me")}
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void intel.deciderTrouvaille(t.id, "pas_moi")}
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-bold border cursor-pointer transition-colors ${
                              t.statut === "rejected"
                                ? "bg-rose-600 text-white border-rose-600"
                                : "bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600 hover:border-rose-500"
                            }`}
                          >
                            <XCircle className="w-3.5 h-3.5" />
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

        {/* GLOBAL SCORE + 5-SCENARIO BREAKDOWN (CLEAN FULL-WIDTH 2-COL GRID) */}
        {evalData && (
          <div className="grid md:grid-cols-12 gap-5 pt-1 items-center rounded-2xl border-2 border-slate-900 dark:border-slate-700 bg-slate-50 dark:bg-slate-950/60 p-5">
            <div className="md:col-span-5 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    {tr("Score d'exposition global", "Overall Exposure Score")}
                  </div>
                  <div className="flex items-baseline gap-2 mt-1">
                    <span className="text-5xl font-black text-slate-900 dark:text-white">{evalData.score}</span>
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

              <p className="text-xs text-slate-600 dark:text-slate-300 m-0">
                {tr(
                  "Calculé uniquement à partir de vos correspondances confirmées et de la sensibilité des données détectées.",
                  "Computed exclusively from your verified matches and the sensitivity of the exposed data."
                )}
              </p>
            </div>

            <div className="md:col-span-7 space-y-2.5 md:border-l md:border-slate-200 md:dark:border-slate-800 md:pl-5">
              <div className="text-xs font-extrabold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                {tr("Risque par type de menace (5 scénarios)", "Threat Breakdown (5 Scenarios)")}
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
                  <div className="h-2 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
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
        )}
      </section>

      {/* PERSONA & RELATIONSHIP GRAPH (STRICTLY CONFIRMED FINDINGS OF VERIFIED USER) */}
      <section
        id="persona-graph"
        className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-white dark:bg-slate-900 p-6 shadow-[5px_5px_0_#0f1722] space-y-5 scroll-mt-24"
      >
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
                "Synthèse claire et explicable générée exclusivement à partir de vos résultats confirmés.",
                "Clear, explainable deduction summary generated strictly from your verified findings."
              )}
            </p>
          </div>

          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-700 text-xs font-bold text-emerald-800 dark:text-emerald-300">
            <Lock className="w-3.5 h-3.5" />
            {tr("Données vérifiées uniquement", "Verified user findings only")}
          </span>
        </div>

        {intel.needsConfirmation || !intel.fiche ? (
          <div className="rounded-2xl border-2 border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950/50 p-6 text-center space-y-2">
            <UserCheck className="w-7 h-7 mx-auto text-[#0f766e] dark:text-teal-400" />
            <div className="text-sm font-extrabold text-slate-900 dark:text-white">
              {tr("Aucune correspondance confirmée pour le moment", "No confirmed matches selected yet")}
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300 max-w-xl mx-auto m-0">
              {tr(
                "Cliquez sur « C'est moi » sur au moins une correspondance ci-dessus pour afficher votre graphe relationnel et les risques exploités — sans inclure d'homonymes.",
                "Click 'It's me' on at least one match above to view your relationship graph and what an attacker could deduce—strictly excluding homonyms."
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
                    `${intel.fiche.trouvaillesEcartees} élément(s) non confirmé(s) ou hors périmètre ont été exclus.`,
                    `${intel.fiche.trouvaillesEcartees} unverified or out-of-scope item(s) were excluded.`
                  )}
                </span>
              </div>
            )}

            {/* Concise Confirmed Profile Summary (only shows meaningful non-empty data) */}
            {(intel.fiche.attributs.length > 0 ||
              intel.fiche.services.length > 0 ||
              intel.fiche.centresInteret.length > 0) && (
              <div className="grid md:grid-cols-2 gap-3">
                {intel.fiche.attributs.length > 0 && (
                  <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 bg-slate-50/70 dark:bg-slate-950/60 space-y-2">
                    <div className="text-xs font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                      {tr("Informations publiquement reliées à votre identité", "Public Details Linked to Your Identity")}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {intel.fiche.attributs.map((a, idx) => (
                        <span
                          key={`${a.type}-${idx}`}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-teal-50 dark:bg-teal-950/60 text-[#0f766e] dark:text-teal-300 border border-teal-200 dark:border-teal-800 text-xs font-bold"
                        >
                          <span>{attributeLabel(a.type, tr)}</span>
                          {a.domaines.length > 0 && (
                            <span className="text-[11px] font-medium opacity-80">
                              ({a.domaines.map((d) => nomSite(d)).join(", ")})
                            </span>
                          )}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {(intel.fiche.services.length > 0 || intel.fiche.centresInteret.length > 0) && (
                  <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 bg-slate-50/70 dark:bg-slate-950/60 space-y-2">
                    <div className="text-xs font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                      {tr("Services & centres d'intérêt déduits", "Services & Interests Identified")}
                    </div>
                    <div className="text-xs text-slate-800 dark:text-slate-200 space-y-1.5">
                      {intel.fiche.services.length > 0 && (
                        <div>
                          <strong>{tr("Plateformes :", "Platforms:")}</strong>{" "}
                          {intel.fiche.services.map((s) => serviceLabel(s, tr)).join(", ")}
                        </div>
                      )}
                      {intel.fiche.centresInteret.length > 0 && (
                        <div>
                          <strong>{tr("Centres d'intérêt :", "Interests:")}</strong>{" "}
                          {intel.fiche.centresInteret.map((c) => interestLabel(c, tr)).join(", ")}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Graph + Clear Attacker Deductions */}
            <div className="grid lg:grid-cols-12 gap-5">
              {/* Relationship Graph */}
              <div className="lg:col-span-6 rounded-2xl border-2 border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950/60 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-extrabold text-slate-900 dark:text-white m-0">
                    {tr("Graphe relationnel vérifié", "Verified Relationship Graph")}
                  </h3>
                  <span className="text-[11px] font-semibold text-slate-500">
                    {graphLinks.length} {tr("lien(s) confirmé(s)", "confirmed link(s)")}
                  </span>
                </div>
                {graphLinks.length >= 1 ? (
                  <VerifiedRelationshipGraphSvg fiche={intel.fiche} tr={tr} />
                ) : (
                  <p className="text-xs text-slate-600 dark:text-slate-300 m-0 py-8 text-center">
                    {tr(
                      "Confirmez davantage de correspondances pour visualiser vos liens publics.",
                      "Confirm more matches above to expand the relationship graph."
                    )}
                  </p>
                )}
              </div>

              {/* Direct Attacker Scenarios */}
              <div className="lg:col-span-6 rounded-2xl border-2 border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/60 p-4 space-y-3">
                <div className="flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                  <h3 className="text-sm font-extrabold text-slate-900 dark:text-white m-0">
                    {tr("Ce qu'un attaquant pourrait tenter", "Potential Exploitation Scenarios")}
                  </h3>
                </div>

                {intel.fiche.scenarios.length === 0 ? (
                  <p className="text-xs text-slate-600 dark:text-slate-300 m-0">
                    {tr(
                      "Les éléments actuellement confirmés ne suffisent pas pour combiner une attaque ciblée.",
                      "Your currently confirmed details do not expose enough combined attributes for targeted attack scenarios."
                    )}
                  </p>
                ) : (
                  <div className="space-y-3">
                    {intel.fiche.scenarios.map((s) => (
                      <div
                        key={s.code}
                        className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 space-y-2.5"
                      >
                        <div className="flex items-start gap-2">
                          <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                          <div className="space-y-1">
                            <div className="text-xs font-extrabold text-slate-900 dark:text-white">
                              {attackScenarioLabel(s.code, tr)}
                            </div>
                            <p className="text-xs text-slate-700 dark:text-slate-300 m-0 leading-relaxed">
                              {attackScenarioExplanation(s.code, s.explication, tr)}
                            </p>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                          <span className="font-semibold text-slate-500">
                            {tr("Basé sur :", "Exposed inputs:")}
                          </span>
                          {s.types.map((t) => (
                            <span
                              key={t}
                              className="px-2 py-0.5 rounded-md bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800 font-bold"
                            >
                              {attributeLabel(t, tr)}
                            </span>
                          ))}
                        </div>

                        <div className="rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 px-3 py-2 text-xs text-emerald-900 dark:text-emerald-200">
                          <strong>{tr("Comment vous protéger : ", "How to protect yourself: ")}</strong>
                          {protectionAdvice(s.code, tr)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
