"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";
import { LessonPedagogy } from "@/components/LessonPedagogy";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  GraduationCap,
  MessageSquare,
  BookOpen,
  Award,
  CheckCircle2,
  ExternalLink,
  Scale,
  ArrowRight,
  ArrowLeft,
  FolderLock,
  FileText,
  ChevronDown,
  ChevronUp,
  Search,
  Sparkles,
  MailWarning,
  Flag,
  Trash2,
  ShieldAlert,
  ShieldCheck,
  Shuffle,
  Layers,
} from "lucide-react";
import { apiFetch, TutorCatalogue } from "@/lib/api-client";
import { Badge, Card, useConfirm, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

interface RagCitation {
  lesson_id?: string;
  title: string;
  module_label?: string;
  module_href?: string;
  relevance?: number;
  source_name: string;
  source_url: string;
  validated_at: string;
}

interface RagAnswer {
  grounded: boolean;
  out_of_scope: boolean;
  mode?: string;
  confidence?: number;
  answer: string;
  citations: RagCitation[];
}

interface RagMessage {
  id: number;
  question: string;
  response: RagAnswer;
}

interface LegalTrainingData {
  processing_register: Array<{ id: string; module: string; purpose: string; legal_basis: string; retention: string }>;
  legal_mapping: Array<{ framework: string; articles: string; status: string }>;
}

interface SimMessage {
  id: string;
  scenario_type: string;
  difficulty: number;
  channel: string;
  subject: string;
  body_text: string;
  fictional_brand: string;
  is_phishing?: boolean;
  sender?: string;
  reply_to?: string;
  auth_header?: string;
  preview_url?: string;
  verdict_correct?: boolean | null;
  clues: string[];
  status: string;
}

interface SimStats {
  total: number;
  reported: number;
  clicked: number;
  detection_rate: number;
  avg_reaction_seconds: number | null;
}

type TutorTab = "courses" | "simulator" | "assistant" | "progress";

const TRACK_ICON_MAP: Record<string, React.ReactNode> = {
  self_search: <Search className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />,
  letters_reports: <FileText className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />,
  fraud_inspector: <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400" />,
  systems_network_security: <Scale className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />,
};

function TutorPage() {
  const { locale, tr } = useI18n();
  const { pushToast } = useToast();
  const confirm = useConfirm();
  const [tab, setTab] = useState<TutorTab>("courses");
  const [data, setData] = useState<TutorCatalogue | null>(null);
  const [legalTraining, setLegalTraining] = useState<LegalTrainingData | null>(null);

  const [selectedModule, setSelectedModule] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [activeLessonId, setActiveLessonId] = useState<string | null>(null);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, Record<number, number>>>({});
  const [quizFeedback, setQuizFeedback] = useState<
    Record<
      string,
      {
        passed: boolean;
        score: number;
        nextDays: number;
        correctCount: number;
        totalQuestions: number;
        details: Array<{
          question_index: number;
          correct: boolean;
          correct_index: number;
          explanation: string;
        }>;
      }
    >
  >({});

  const [question, setQuestion] = useState("");
  const [ragHistory, setRagHistory] = useState<RagMessage[]>([]);
  const [asking, setAsking] = useState(false);

  const [showDpiaTable, setShowDpiaTable] = useState(false);

  // Phishing Training Lab state (dedicated Simulator tab)
  const [simInbox, setSimInbox] = useState<SimMessage[]>([]);
  const [simStats, setSimStats] = useState<SimStats | null>(null);
  const [activeSimId, setActiveSimId] = useState<string | null>(null);
  const [simOpenedAt, setSimOpenedAt] = useState<number>(Date.now());
  const [launchingSim, setLaunchingSim] = useState(false);

  const loadSimulation = async () => {
    try {
      const box = await apiFetch<{ messages: SimMessage[]; stats: SimStats }>("/api/v1/simulation/inbox");
      setSimInbox(box.messages);
      setSimStats(box.stats);
      if (box.messages.length > 0 && !activeSimId) {
        setActiveSimId(box.messages[0].id);
      }
    } catch {
      // unauthenticated
    }
  };

  const loadCatalogue = async (lang: string = locale) => {
    try {
      const [cat, comp] = await Promise.all([
        apiFetch<TutorCatalogue>(`/api/v1/tutor/catalogue?lang=${encodeURIComponent(lang)}`),
        apiFetch<LegalTrainingData>("/api/v1/compliance/overview"),
      ]);
      setData(cat);
      setLegalTraining(comp);
    } catch {
      // unauthenticated
    }
  };

  useEffect(() => {
    void loadCatalogue(locale);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locale]);

  useEffect(() => {
    loadSimulation();
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const qTab = sp.get("tab");
      const qLesson = sp.get("lesson");
      if (window.location.hash === "#legal-training" || qTab === "legal") {
        setTab("courses");
        setSelectedModule("systems_network_security");
        setShowDpiaTable(true);
      } else if (qTab === "training" || qTab === "simulation") {
        setTab("simulator");
      } else if (qTab === "fraud") {
        setTab("courses");
        setSelectedModule("fraud_inspector");
      } else if (qTab === "letters" || qTab === "reports") {
        setTab("courses");
        setSelectedModule("letters_reports");
      } else if (qTab === "self_search") {
        setTab("courses");
        setSelectedModule("self_search");
      }
      if (qLesson) {
        setTab("courses");
        setActiveLessonId(qLesson);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const completedSet = useMemo(() => {
    const s = new Set<string>();
    if (!data?.progress) return s;
    Object.values(data.progress).forEach((p) => {
      p.completed_lessons?.forEach((id) => s.add(id));
    });
    return s;
  }, [data]);

  const filteredLessons = useMemo(() => {
    if (!data?.lessons) return [];
    const q = searchQuery.trim().toLowerCase();
    return data.lessons.filter((l) => {
      if (selectedModule !== "all" && l.module_key !== selectedModule) return false;
      if (q && !`${l.title} ${l.summary} ${l.module_label || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [data, selectedModule, searchQuery]);

  const activeLesson = useMemo(() => {
    if (!activeLessonId || !data?.lessons) return null;
    return data.lessons.find((l) => l.id === activeLessonId) || null;
  }, [activeLessonId, data]);

  const activeIndex = activeLesson ? filteredLessons.findIndex((l) => l.id === activeLesson.id) : -1;

  const askQuestion = async (qText: string) => {
    const clean = qText.trim();
    if (!clean) return;
    setAsking(true);
    try {
      const res = await apiFetch<RagAnswer>("/api/v1/tutor/ask", {
        method: "POST",
        body: JSON.stringify({ question: clean, language: locale }),
      });
      setRagHistory((prev) => [...prev, { id: Date.now(), question: clean, response: res }]);
      setQuestion("");
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur de requête", "Request failed"), "error");
    } finally {
      setAsking(false);
    }
  };

  const askTutor = async (e: React.FormEvent) => {
    e.preventDefault();
    await askQuestion(question);
  };

  const submitQuiz = async (lessonId: string, questionCount: number) => {
    const picks = selectedAnswers[lessonId] || {};
    const answers = Array.from({ length: questionCount }, (_, idx) =>
      typeof picks[idx] === "number" ? picks[idx] : -1
    );
    try {
      const res = await apiFetch<{
        score: number;
        passed: boolean;
        next_review_in_days: number;
        correct_count?: number;
        total_questions?: number;
        details?: Array<{
          question_index: number;
          correct: boolean;
          correct_index: number;
          explanation: string;
        }>;
      }>("/api/v1/tutor/quiz/submit", {
        method: "POST",
        body: JSON.stringify({ lesson_id: lessonId, answers, language: locale }),
      });
      const totalQuestions = res.total_questions ?? questionCount;
      const correctCount = res.correct_count ?? (res.passed ? totalQuestions : 0);
      setQuizFeedback((prev) => ({
        ...prev,
        [lessonId]: {
          passed: res.passed,
          score: res.score,
          nextDays: res.next_review_in_days,
          correctCount,
          totalQuestions,
          details: res.details ?? [],
        },
      }));
      pushToast(
        tr(
          `Quiz : ${correctCount}/${totalQuestions} (${res.score}%) — ${res.passed ? "Validé" : "À revoir"}`,
          `Quiz: ${correctCount}/${totalQuestions} (${res.score}%) — ${res.passed ? "Passed" : "Needs review"}`
        ),
        res.passed ? "success" : "info"
      );
      await loadCatalogue(locale);
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur lors du quiz", "Quiz submission failed"), "error");
    }
  };

  const nextLesson = useMemo(() => {
    if (!data?.lessons?.length) return null;
    return data.lessons.find((l) => !completedSet.has(l.id)) || data.lessons[0];
  }, [data, completedSet]);

  const activeSim = useMemo(() => {
    if (!simInbox.length) return null;
    return simInbox.find((m) => m.id === activeSimId) || simInbox[0];
  }, [simInbox, activeSimId]);

  const SIMULATOR_CASES = [
    { key: "urgent_delivery", title: tr("Cas 01 · Avis de colis en attente", "Case 01 · Customs Parcel Notice"), sub: "RapidPost / La Poste", hint: tr("Inspectez domaine, Reply-To et SPF/DMARC", "Inspect domain, Reply-To & SPF/DMARC") },
    { key: "legit_parcel_pickup", title: tr("Cas 02 · Retrait en bureau de poste", "Case 02 · Post Office Pickup Notice"), sub: "La Poste Tunisienne", hint: tr("Expéditeur officiel vs lien de suivi", "Official sender vs tracking portal") },
    { key: "bank_mfa_reset", title: tr("Cas 03 · Virement sortant en attente", "Case 03 · Outbound Wire Hold"), sub: "BIAT Sécurité", hint: tr("Analysez la structure du domaine et DMARC", "Check subdomain structure & DMARC") },
    { key: "legit_bank_alert", title: tr("Cas 04 · Connexion nouvel appareil", "Case 04 · New Device Sign-in Notice"), sub: "BIAT Notification", hint: tr("Vérifiez la procédure et l'absence de lien", "Inspect procedure & absence of link") },
    { key: "oauth_consent_trap", title: tr("Cas 05 · Jeton OAuth Calendar-Sync", "Case 05 · OAuth Token Renewal"), sub: "Workspace IT Operations", hint: tr("Demande d'accès OAuth tiers", "Third-party OAuth consent request") },
    { key: "legit_security_log", title: tr("Cas 06 · Alerte Passkey ajoutée", "Case 06 · New Passkey Added"), sub: "GitHub Security", hint: tr("Vérifiez le domaine racine et l'URL", "Inspect root domain and target link") },
    { key: "hr_policy_update", title: tr("Cas 07 · Grille salariale 2026", "Case 07 · 2026 Compensation Schedule"), sub: "Portail Paie & RH", hint: tr("Document interne & adresse de réponse", "Internal doc & Reply-To check") },
    { key: "legit_campus_schedule", title: tr("Cas 08 · Planning examens S2", "Case 08 · Exam Timetable Update"), sub: "Scolarité INSAT", hint: tr("Domaine académique .rnu.tn & intranet", "Academic .rnu.tn domain & portal") },
    { key: "tax_refund_scam", title: tr("Cas 09 · Régularisation fiscale 340 TND", "Case 09 · Tax Refund 340 TND"), sub: "Portail e-Fiscalité & CNSS", hint: tr("Vérifiez le TLD et la demande de RIB", "Inspect TLD & IBAN/card request") },
    { key: "social_copyright_strike", title: tr("Cas 10 · Contestation droits d'auteur", "Case 10 · Copyright Claim Notice"), sub: "Meta Policy Desk", hint: tr("Délai court et domaine d'appel", "Short deadline & appeal domain") },
    { key: "ceo_giftcard_fraud", title: tr("Cas 11 · Mise à jour RIB fournisseur", "Case 11 · Vendor IBAN Update"), sub: tr("Direction Financière", "Finance Leadership"), hint: tr("SPF/DMARC Gmail vs usurpation dirigeant", "Gmail SPF pass vs executive BEC") },
    { key: "homoglyph_google_alert", title: tr("Cas 12 · Accès compte inhabituel", "Case 12 · Unusual Account Sign-in"), sub: "Support Sécurité Compte", hint: tr("Homoglyphe & encodage Punycode xn--", "Lookalike domain & Punycode xn--") },
  ];

  const launchScenario = async (scenarioType: string) => {
    setLaunchingSim(true);
    try {
      const created = await apiFetch<{ id: string }>("/api/v1/simulation/launch", {
        method: "POST",
        body: JSON.stringify({
          scenario_type: scenarioType,
          difficulty: 3,
          channel: "in_app",
          allowed_attribute_types: ["full_name", "city", "employer", "school"],
          bypass_weekly_cap_for_test: true,
          language: locale,
        }),
      });
      setSimOpenedAt(Date.now());
      await loadSimulation();
      setActiveSimId(created.id);
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Impossible de lancer l'exercice", "Unable to launch drill"), "error");
    } finally {
      setLaunchingSim(false);
    }
  };

  const launchRandomChallenge = async () => {
    const recentTypes = new Set(simInbox.slice(0, 3).map((m) => m.scenario_type));
    const pool = SIMULATOR_CASES.filter((c) => !recentTypes.has(c.key));
    const candidates = pool.length ? pool : SIMULATOR_CASES;
    const pick = candidates[Math.floor(Math.random() * candidates.length)];
    await launchScenario(pick.key);
  };

  const recordSimDecision = async (id: string, event: "reported" | "trusted") => {
    const delaySec = Math.max(1, Math.round((Date.now() - simOpenedAt) / 1000));
    await apiFetch(`/api/v1/simulation/${id}/event`, {
      method: "POST",
      body: JSON.stringify({ event, reaction_delay_seconds: delaySec }),
    });
    await loadSimulation();
  };

  const resetTrainingData = async () => {
    const ok = await confirm({
      title: tr("Réinitialiser l'historique", "Reset Drill History"),
      message: tr("Effacer les exercices terminés pour repartir à zéro ?", "Clear completed drills and reset your simulator score?"),
      confirmLabel: tr("Réinitialiser", "Reset"),
      tone: "danger",
    });
    if (!ok) return;
    await apiFetch("/api/v1/simulation/stop-and-purge", { method: "DELETE" });
    setActiveSimId(null);
    pushToast(tr("Historique réinitialisé", "Drill history cleared"), "success");
    await loadSimulation();
  };

  const progressPct = data && data.total_lessons > 0 ? Math.round((data.completed_count / data.total_lessons) * 100) : 0;

  const starterQuestions = [
    tr("Quelle est la différence entre une Lettre RGPD et un Signalement ?", "What is the difference between a GDPR Letter and a Report?"),
    tr("Que faire après 30 jours sans réponse à une lettre RGPD ?", "What should I do after 30 days with no reply to a GDPR letter?"),
    tr("Quels signaux rouges trahissent un formulaire piégé ?", "Which red flags reveal a dangerous web form?"),
    tr("Quelle est la différence entre Passkey et SMS pour la MFA ?", "What is the difference between Passkey and SMS for MFA?"),
  ];

  return (
    <div className="space-y-6 pg-animate-up">
      {/* Hero Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="check-title flex items-center gap-2.5">
            <GraduationCap className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
            {tr("Tuteur Vie Privée & Droits Numériques", "Privacy Tutor & Digital Rights")}
          </h1>
          <p className="check-intro !mb-0 max-w-2xl">
            {tr(
              "Des cours visuels et pratiques alignés sur chaque section de PrivacyGuard, avec schémas, tableaux comparatifs et quiz interactifs.",
              "Visual, practical courses aligned with each PrivacyGuard section, featuring diagrams, comparison tables, and validation quizzes."
            )}
          </p>
        </div>

        {data && (
          <div className="flex items-center gap-3 bg-white dark:bg-[#111827] border-2 border-slate-900 dark:border-slate-700 rounded-2xl px-4 py-2.5 shadow-sm shrink-0">
            <div className="space-y-1 min-w-[140px]">
              <div className="flex items-center justify-between text-xs font-bold text-slate-700 dark:text-slate-200">
                <span>{tr("Progression", "Progress")}</span>
                <span className="text-[#0f766e] dark:text-teal-400">
                  {data.completed_count}/{data.total_lessons}
                </span>
              </div>
              <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-[#0f766e] dark:bg-teal-500 rounded-full transition-all" style={{ width: `${progressPct}%` }} />
              </div>
            </div>
            {data.certificate_eligible && (
              <Badge variant="emerald">
                <Award className="w-3.5 h-3.5" /> {tr("Certifié", "Certified")}
              </Badge>
            )}
          </div>
        )}
      </div>

      {/* 4 Main Tabs */}
      <div className="flex flex-wrap gap-1.5 bg-slate-200/80 dark:bg-slate-800/80 p-1.5 rounded-2xl w-fit">
        {(
          [
            { id: "courses", label: tr("Parcours & Cours", "Tracks & Courses"), icon: BookOpen },
            { id: "simulator", label: tr("Simulateur Phishing", "Phishing Simulator"), icon: MailWarning },
            { id: "assistant", label: tr("Assistant IA", "AI Assistant"), icon: MessageSquare },
            { id: "progress", label: tr("Ma Progression", "My Progress"), icon: Award },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                active
                  ? "bg-white dark:bg-[#0f1722] text-slate-900 dark:text-teal-300 shadow-sm"
                  : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <Icon className={`w-4 h-4 ${active ? "text-[#0f766e] dark:text-teal-400" : ""}`} />
              {item.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: SECTION-ALIGNED TRACKS & RICH PEDAGOGICAL READER */}
      {tab === "courses" && (
        <div className="space-y-6">
          {activeLesson ? (
            <Card className="p-6 sm:p-8 space-y-6 border-2 border-slate-900 dark:border-slate-700">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setActiveLessonId(null)}
                  className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-600 dark:text-slate-300 hover:text-[#0f766e] dark:hover:text-teal-400 cursor-pointer"
                >
                  <ArrowLeft className="w-4 h-4" /> {tr("Retour aux parcours", "Back to tracks")}
                </button>

                <div className="flex items-center gap-2 flex-wrap">
                  {activeLesson.module_label && <Badge variant="slate">{activeLesson.module_label}</Badge>}
                  <Badge variant="emerald">{activeLesson.level}</Badge>
                  <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{activeLesson.duration_minutes} min</span>
                  {completedSet.has(activeLesson.id) && (
                    <Badge variant="emerald">
                      <CheckCircle2 className="w-3.5 h-3.5" /> {tr("Validé", "Completed")}
                    </Badge>
                  )}
                </div>
              </div>

              <div className="space-y-6 max-w-4xl">
                {/* Step 1: Clear Concept & Narrative */}
                <div className="space-y-2.5">
                  <div className="text-[11px] font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
                    {tr("1. L'essentiel du cours", "1. Core Concept")}
                  </div>
                  <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900 dark:text-white leading-snug">
                    {activeLesson.title}
                  </h2>
                  <p className="text-sm text-slate-600 dark:text-slate-300 font-medium">{activeLesson.summary}</p>
                  <div className="p-4 rounded-2xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-sm text-slate-800 dark:text-slate-200 leading-relaxed whitespace-pre-line">
                    {activeLesson.content_md}
                  </div>
                </div>

                {/* Step 2: Visual Diagram + Do/Don't + Comparison Table */}
                <div className="space-y-2.5">
                  <div className="text-[11px] font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
                    {tr("2. Schéma visuel & tableau comparatif", "2. Visual Guide & Comparison Table")}
                  </div>
                  <LessonPedagogy lessonId={activeLesson.id} locale={locale} />
                </div>

                {/* Step 3: Key Takeaways */}
                {activeLesson.key_points && activeLesson.key_points.length > 0 && (
                  <div className="rounded-2xl bg-teal-50/70 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-800 p-4 space-y-2">
                    <div className="text-xs font-extrabold uppercase tracking-wide text-[#0f766e] dark:text-teal-300">
                      {tr("3. Réflexes clés à retenir", "3. Key Takeaways")}
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-700 dark:text-slate-200">
                      {activeLesson.key_points.map((kp, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="text-[#0f766e] dark:text-teal-400 font-bold">•</span>
                          <span>{kp}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Step 4: Multi-Question Interactive Quiz */}
                {activeLesson.quiz.length > 0 && (() => {
                  const picks = selectedAnswers[activeLesson.id] || {};
                  const answeredCount = Object.keys(picks).length;
                  const totalQ = activeLesson.quiz.length;
                  const fb = quizFeedback[activeLesson.id];

                  return (
                    <div className="rounded-2xl bg-slate-50 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-700 p-5 space-y-5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-xs font-extrabold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                          {tr(
                            `4. Quiz de validation (${totalQ} questions)`,
                            `4. Validation Quiz (${totalQ} questions)`
                          )}
                        </div>
                        <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                          {answeredCount}/{totalQ} {tr("répondues", "answered")}
                        </span>
                      </div>

                      <div className="space-y-4">
                        {activeLesson.quiz.map((q, qIdx) => {
                          const selectedOpt = picks[qIdx];
                          const detail = fb?.details?.find((d) => d.question_index === qIdx);
                          const explanationText = detail?.explanation || q.explanation;

                          return (
                            <div key={qIdx} className="rounded-xl bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-4 space-y-2.5">
                              <div className="flex items-start justify-between gap-2">
                                <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                                  {qIdx + 1}. {q.question}
                                </div>
                                {detail && (
                                  <Badge variant={detail.correct ? "emerald" : "rose"}>
                                    {detail.correct ? tr("Correct", "Correct") : tr("À revoir", "Review")}
                                  </Badge>
                                )}
                              </div>

                              <div className="space-y-1.5">
                                {q.options.map((opt, optIdx) => {
                                  const isPicked = selectedOpt === optIdx;
                                  const isRightAnswer = detail && detail.correct_index === optIdx;
                                  const isWrongPick = detail && isPicked && !detail.correct;
                                  return (
                                    <button
                                      key={optIdx}
                                      type="button"
                                      onClick={() =>
                                        setSelectedAnswers((prev) => ({
                                          ...prev,
                                          [activeLesson.id]: {
                                            ...(prev[activeLesson.id] || {}),
                                            [qIdx]: optIdx,
                                          },
                                        }))
                                      }
                                      className={`flex items-center justify-between gap-2 w-full text-start px-3.5 py-2.5 rounded-xl border text-xs font-medium transition-colors cursor-pointer ${
                                        isRightAnswer
                                          ? "border-emerald-500 bg-emerald-50 dark:bg-emerald-950/60 text-emerald-950 dark:text-emerald-200 font-semibold"
                                          : isWrongPick
                                          ? "border-rose-400 bg-rose-50 dark:bg-rose-950/60 text-rose-950 dark:text-rose-200"
                                          : isPicked
                                          ? "border-[#0f766e] dark:border-teal-400 bg-teal-50 dark:bg-teal-950/50 text-teal-950 dark:text-teal-200 font-semibold"
                                          : "border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-[#0f766e] dark:hover:border-teal-500 text-slate-800 dark:text-slate-200"
                                      }`}
                                    >
                                      <span>{opt}</span>
                                      {isPicked && !detail && (
                                        <span className="text-[11px] text-[#0f766e] dark:text-teal-400 font-bold">●</span>
                                      )}
                                    </button>
                                  );
                                })}
                              </div>

                              {fb && explanationText && (
                                <div
                                  className={`text-xs px-3 py-2 rounded-lg border ${
                                    detail?.correct
                                      ? "bg-emerald-50/70 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200"
                                      : "bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300"
                                  }`}
                                >
                                  <span className="font-semibold">{tr("Explication :", "Explanation:")} </span>
                                  {explanationText}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                        <button
                          type="button"
                          disabled={answeredCount < totalQ}
                          onClick={() => submitQuiz(activeLesson.id, totalQ)}
                          className="px-4 py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 dark:hover:bg-teal-400 disabled:opacity-40 text-white dark:text-slate-950 text-xs font-bold cursor-pointer shadow-sm"
                        >
                          {tr("Valider mes réponses", "Submit answers")}
                        </button>
                        {answeredCount < totalQ && (
                          <span className="text-[11px] text-slate-500 dark:text-slate-400">
                            {tr(
                              "Répondez à toutes les questions pour valider.",
                              "Answer all questions to submit."
                            )}
                          </span>
                        )}
                      </div>

                      {fb && (
                        <div
                          className={`text-xs font-semibold px-3.5 py-2.5 rounded-xl ${
                            fb.passed
                              ? "bg-emerald-100 dark:bg-emerald-950/60 text-emerald-900 dark:text-emerald-200"
                              : "bg-amber-100 dark:bg-amber-950/60 text-amber-900 dark:text-amber-200"
                          }`}
                        >
                          {fb.passed
                            ? tr(
                                `Bravo ! ${fb.correctCount}/${fb.totalQuestions} (${fb.score}%) — Révision planifiée dans ${fb.nextDays} j.`,
                                `Great! ${fb.correctCount}/${fb.totalQuestions} (${fb.score}%) — Next review in ${fb.nextDays}d.`
                              )
                            : tr(
                                `${fb.correctCount}/${fb.totalQuestions} (${fb.score}%) — Relisez les explications ci-dessus et réessayez.`,
                                `${fb.correctCount}/${fb.totalQuestions} (${fb.score}%) — Review the explanations above and try again.`
                              )}
                        </div>
                      )}
                    </div>
                  );
                })()}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
                <div className="flex flex-wrap items-center gap-4 text-xs">
                  <a
                    href={activeLesson.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-semibold text-[#0f766e] dark:text-teal-400 hover:underline"
                  >
                    {tr("Source officielle", "Official source")}: {activeLesson.source_name} <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                  {activeLesson.module_href && (
                    <Link
                      href={activeLesson.module_href}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-50 dark:bg-teal-950/60 border border-teal-200 dark:border-teal-800 font-bold text-[#0f766e] dark:text-teal-300 hover:bg-teal-100"
                    >
                      {tr("Pratiquer dans l'outil", "Practice in PrivacyGuard")} <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  )}
                  {activeLesson.module_key === "fraud_inspector" && (
                    <button
                      type="button"
                      onClick={() => {
                        setActiveLessonId(null);
                        setSelectedModule("fraud_inspector");
                      }}
                      className="inline-flex items-center gap-1 font-bold text-rose-700 dark:text-rose-400 hover:underline cursor-pointer"
                    >
                      {tr("Simulateur Phishing", "Phishing Simulator Lab")} <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={activeIndex <= 0}
                    onClick={() => activeIndex > 0 && setActiveLessonId(filteredLessons[activeIndex - 1].id)}
                    className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold disabled:opacity-40 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
                  >
                    ← {tr("Précédent", "Previous")}
                  </button>
                  <button
                    type="button"
                    disabled={activeIndex < 0 || activeIndex >= filteredLessons.length - 1}
                    onClick={() =>
                      activeIndex >= 0 &&
                      activeIndex < filteredLessons.length - 1 &&
                      setActiveLessonId(filteredLessons[activeIndex + 1].id)
                    }
                    className="px-3 py-1.5 rounded-xl bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 text-xs font-bold disabled:opacity-40 hover:bg-[#0f766e] cursor-pointer"
                  >
                    {tr("Suivant", "Next")} →
                  </button>
                </div>
              </div>
            </Card>
          ) : (
            <>
              {/* 4 Section-Aligned Learning Track Cards + Search */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                    <Layers className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />
                    {tr("Choisissez un parcours", "Choose a Learning Track")}
                  </div>
                  <div className="relative shrink-0">
                    <Search className="w-3.5 h-3.5 text-slate-400 absolute start-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder={tr("Rechercher un cours ou quiz...", "Search lessons or topics...")}
                      className="ps-8 pe-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs w-60 focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                </div>

                <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
                  {/* All Tracks card */}
                  <button
                    type="button"
                    onClick={() => setSelectedModule("all")}
                    className={`text-start p-3.5 rounded-2xl border-2 transition-all cursor-pointer flex flex-col justify-between gap-2 ${
                      selectedModule === "all"
                        ? "border-[#0f766e] dark:border-teal-400 bg-teal-50/60 dark:bg-teal-950/40 shadow-sm"
                        : "border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] hover:border-slate-400"
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="text-xs font-extrabold text-slate-900 dark:text-white">
                        {tr("Tous les parcours", "All Tracks")}
                      </div>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        {tr("Vue complète des 24 cours & quiz", "All 24 curated lessons & quizzes")}
                      </p>
                    </div>
                    <div className="text-[11px] font-bold text-[#0f766e] dark:text-teal-400">
                      {data ? `${data.completed_count}/${data.total_lessons}` : "0/24"} {tr("validés", "completed")}
                    </div>
                  </button>

                  {data?.modules?.map((m) => {
                    const modLessons = data.lessons.filter((l) => l.module_key === m.key);
                    const modDone = modLessons.filter((l) => completedSet.has(l.id)).length;
                    const active = selectedModule === m.key;
                    const pct = modLessons.length ? Math.round((modDone / modLessons.length) * 100) : 0;
                    return (
                      <button
                        key={m.key}
                        type="button"
                        onClick={() => setSelectedModule(m.key)}
                        className={`text-start p-3.5 rounded-2xl border-2 transition-all cursor-pointer flex flex-col justify-between gap-2 ${
                          active
                            ? "border-[#0f766e] dark:border-teal-400 bg-teal-50/60 dark:bg-teal-950/40 shadow-sm"
                            : "border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] hover:border-slate-400"
                        }`}
                      >
                        <div className="space-y-1">
                          <div className="flex items-center justify-between gap-1.5">
                            {TRACK_ICON_MAP[m.key]}
                            <span className="text-[11px] font-bold text-slate-500 dark:text-slate-400">
                              {modDone}/{modLessons.length}
                            </span>
                          </div>
                          <div className="text-xs font-extrabold text-slate-900 dark:text-white leading-snug">
                            {m.label}
                          </div>
                          <p className="text-[11px] text-slate-500 dark:text-slate-400 line-clamp-2">{m.description}</p>
                        </div>
                        <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                          <div
                            className="h-full bg-[#0f766e] dark:bg-teal-400 rounded-full transition-all"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Contextual Summary Banner when Letters/Reports track selected */}
              {selectedModule === "letters_reports" && (
                <Card className="p-5 border-teal-200 dark:border-teal-800 bg-teal-50/40 dark:bg-teal-950/25 space-y-3">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <div className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                        <FolderLock className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />
                        {tr("Workflow Pratique : Lettre RGPD (30j) → Escalade Signalements INPDP", "Practical Flow: GDPR Letter (30d) → Official Report Escalation")}
                      </div>
                      <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
                        {tr(
                          "1) Écrire au DPO du site (30 jours légaux) • 2) Contrôler l'URL source • 3) Escalader vers l'INPDP/CNIL/plateformes ou signaler directement une urgence.",
                          "1) Write the site's DPO (30-day window) • 2) Verify source URL • 3) Escalate to INPDP/CNIL/platforms or report urgent abuse immediately."
                        )}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2 shrink-0">
                      <Link
                        href="/letters"
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#0f766e] text-white text-xs font-bold"
                      >
                        {tr("Lettres RGPD", "GDPR Letters")} <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                      <Link
                        href="/reports"
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-600 text-white text-xs font-bold"
                      >
                        {tr("Signalements", "Reports")} <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </div>
                  </div>
                </Card>
              )}

              {/* Legal Mapping & DPIA inside Systems/Network/Legal track */}
              {selectedModule === "systems_network_security" && legalTraining && (
                <div id="legal-training">
                  <Card className="p-5 space-y-4">
                    <button
                      type="button"
                      onClick={() => setShowDpiaTable(!showDpiaTable)}
                      className="w-full flex items-center justify-between text-start cursor-pointer"
                    >
                      <div className="flex items-center gap-2">
                        <Scale className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />
                        <div>
                          <h3 className="font-bold text-sm text-slate-900 dark:text-white">
                            {tr("Cartographie Légale & Registre de Traitements (DPIA)", "Legal Mapping & Processing Register (DPIA)")}
                          </h3>
                          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                            {tr("RGPD, Loi 2004-63, Décret-loi 2022-54 et durées de conservation par module.", "GDPR, Law 2004-63, Decree-Law 2022-54 and per-module retention.")}
                          </p>
                        </div>
                      </div>
                      {showDpiaTable ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
                    </button>

                    {showDpiaTable && (
                      <div className="space-y-4 pt-2 border-t border-slate-200 dark:border-slate-800">
                        <div className="grid md:grid-cols-2 gap-3">
                          {legalTraining.legal_mapping.map((lm) => (
                            <div key={lm.framework} className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-900/60">
                              <div className="flex items-center justify-between">
                                <span className="font-bold text-xs text-slate-900 dark:text-white">{lm.framework}</span>
                                <Badge variant="emerald">{lm.status}</Badge>
                              </div>
                              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">{lm.articles}</p>
                            </div>
                          ))}
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-xs text-start">
                            <thead className="bg-slate-50 dark:bg-slate-900 text-slate-600 dark:text-slate-300">
                              <tr>
                                <th className="p-2">{tr("Module", "Module")}</th>
                                <th className="p-2">{tr("Finalité", "Purpose")}</th>
                                <th className="p-2">{tr("Base légale", "Legal basis")}</th>
                                <th className="p-2">{tr("Conservation", "Retention")}</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                              {legalTraining.processing_register.map((row) => (
                                <tr key={row.id}>
                                  <td className="p-2 font-semibold">{row.module}</td>
                                  <td className="p-2">{row.purpose}</td>
                                  <td className="p-2">{row.legal_basis}</td>
                                  <td className="p-2 text-slate-600 dark:text-slate-400">{row.retention}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </Card>
                </div>
              )}

              {/* Courses View: Grouped scannable lists when "All Tracks" is active; focused grid inside a single track */}
              {selectedModule === "all" && !searchQuery.trim() && data?.modules ? (
                <div className="space-y-5">
                  {data.modules.map((m) => {
                    const modLessons = filteredLessons.filter((l) => l.module_key === m.key);
                    if (!modLessons.length) return null;
                    const modDone = modLessons.filter((l) => completedSet.has(l.id)).length;
                    return (
                      <Card key={m.key} className="p-5 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-slate-100 dark:border-slate-800">
                          <div className="flex items-center gap-2.5">
                            {TRACK_ICON_MAP[m.key]}
                            <div>
                              <h3 className="font-extrabold text-sm text-slate-900 dark:text-white m-0">
                                {m.label}
                              </h3>
                              <p className="text-[11px] text-slate-500 dark:text-slate-400 m-0">{m.description}</p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200">
                              {modDone}/{modLessons.length} {tr("validés", "completed")}
                            </span>
                          </div>
                        </div>

                        <div className="divide-y divide-slate-100 dark:divide-slate-800">
                          {modLessons.map((l, idx) => {
                            const done = completedSet.has(l.id);
                            return (
                              <div
                                key={l.id}
                                className="py-3 first:pt-1 last:pb-1 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                              >
                                <div className="flex items-start gap-3 min-w-0">
                                  <span
                                    className={`mt-0.5 w-6 h-6 rounded-lg text-[11px] font-extrabold flex items-center justify-center shrink-0 ${
                                      done
                                        ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                                        : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                                    }`}
                                  >
                                    {done ? <CheckCircle2 className="w-3.5 h-3.5" /> : idx + 1}
                                  </span>
                                  <div className="min-w-0">
                                    <div className="font-bold text-xs sm:text-sm text-slate-900 dark:text-white leading-snug">
                                      {l.title}
                                    </div>
                                    <div className="text-xs text-slate-500 dark:text-slate-400 truncate">
                                      {l.summary}
                                    </div>
                                  </div>
                                </div>

                                <div className="flex items-center gap-3 shrink-0 ps-9 sm:ps-0">
                                  <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 whitespace-nowrap">
                                    {l.duration_minutes} min • {l.quiz.length}Q
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() => setActiveLessonId(l.id)}
                                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-teal-50 dark:bg-teal-950/50 hover:bg-teal-100 text-[#0f766e] dark:text-teal-300 border border-teal-200 dark:border-teal-800 text-xs font-bold cursor-pointer whitespace-nowrap"
                                  >
                                    {done ? tr("Revoir", "Review") : tr("Ouvrir", "Open")}
                                    <ArrowRight className="w-3.5 h-3.5" />
                                  </button>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </Card>
                    );
                  })}
                </div>
              ) : filteredLessons.length === 0 ? (
                <Card className="p-6 text-center text-xs text-slate-500 dark:text-slate-400">
                  {tr("Aucun cours ne correspond à votre recherche.", "No lessons match your search.")}
                </Card>
              ) : (
                <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {filteredLessons.map((l) => {
                    const done = completedSet.has(l.id);
                    return (
                      <Card
                        key={l.id}
                        className="p-5 flex flex-col justify-between gap-4 hover:border-[#0f766e] dark:hover:border-teal-500 transition-all"
                      >
                        <div className="space-y-2.5">
                          <div className="flex items-center justify-between gap-2">
                            {l.module_label ? <Badge variant="slate">{l.module_label}</Badge> : <span />}
                            <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                              <span>{l.duration_minutes} min</span>
                              {done && <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-label={tr("Validé", "Completed")} />}
                            </div>
                          </div>
                          <h4 className="font-bold text-sm text-slate-900 dark:text-white leading-snug">{l.title}</h4>
                          <p className="text-xs text-slate-600 dark:text-slate-300 line-clamp-2 leading-relaxed">{l.summary}</p>
                        </div>

                        <div className="flex items-center justify-between pt-3 border-t border-slate-100 dark:border-slate-800">
                          <span className="text-[11px] font-medium capitalize text-slate-500 dark:text-slate-400">
                            {l.level} • {l.quiz.length}Q
                          </span>
                          <button
                            type="button"
                            onClick={() => setActiveLessonId(l.id)}
                            className="inline-flex items-center gap-1 text-xs font-bold text-[#0f766e] dark:text-teal-400 hover:underline cursor-pointer"
                          >
                            {done ? tr("Revoir le cours", "Review course") : tr("Lire, Schéma & Quiz", "Lesson, Visual & Quiz")}{" "}
                            <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </Card>
                    );
                  })}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* TAB 2: DEDICATED ADVANCED PHISHING & LEGITIMATE SIMULATOR */}
      {tab === "simulator" && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <h3 className="font-extrabold text-lg text-slate-900 dark:text-white flex items-center gap-2">
                <MailWarning className="w-5 h-5 text-rose-600 dark:text-rose-400" />
                {tr("Simulateur d'Analyse : Phishing vs Messages Légitimes (12 cas)", "Phishing vs Legitimate Decision Lab (12 real-world cases)")}
              </h3>
              <p className="text-xs text-slate-600 dark:text-slate-300 max-w-2xl">
                {tr(
                  "Tous les messages ne sont pas des attaques ! Analysez l'expéditeur, Reply-To, SPF/DMARC et le domaine du lien pour distinguer un piège avancé d'une notification légitime.",
                  "Not every alert is a scam! Inspect the From header, Reply-To, SPF/DMARC, and destination domain to distinguish real phishing traps from legitimate notices."
                )}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={launchingSim}
                onClick={launchRandomChallenge}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#0f766e] hover:bg-teal-800 text-white text-xs font-bold cursor-pointer shadow-sm disabled:opacity-50"
              >
                <Shuffle className="w-3.5 h-3.5" />
                {tr("Défi aléatoire (Phishing ou Sûr ?)", "Blind Challenge (Phishing or Safe?)")}
              </button>
              {(simStats?.total ?? 0) > 0 && (
                <button
                  type="button"
                  onClick={resetTrainingData}
                  title={tr("Réinitialiser l'historique", "Reset history")}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-xs font-semibold text-slate-700 dark:text-slate-200 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  {tr("Réinitialiser", "Reset")}
                </button>
              )}
            </div>
          </div>

          {/* Metrics */}
          <div className="grid grid-cols-3 gap-3 max-w-xl">
            <Card className="p-3.5">
              <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">{tr("Cas analysés", "Cases tested")}</div>
              <div className="text-xl font-extrabold text-slate-900 dark:text-white">{simStats?.total ?? 0}</div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">{tr("Précision des verdicts", "Verdict accuracy")}</div>
              <div className="text-xl font-extrabold text-emerald-600 dark:text-emerald-400">{simStats?.detection_rate ?? 0}%</div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">{tr("Temps d'inspection", "Avg inspection")}</div>
              <div className="text-xl font-extrabold text-[#0f766e] dark:text-teal-400">
                {simStats?.avg_reaction_seconds ? `${simStats.avg_reaction_seconds}s` : "—"}
              </div>
            </Card>
          </div>

          <div className="space-y-2.5">
            <div className="text-xs font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {tr("1. Choisissez un cas pratique à diagnostiquer (mélange de pièges et d'e-mails légitimes)", "1. Pick a case to diagnose (mix of phishing traps & legitimate emails)")}
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {SIMULATOR_CASES.map((sc) => (
                <button
                  key={sc.key}
                  type="button"
                  disabled={launchingSim}
                  onClick={() => launchScenario(sc.key)}
                  className="text-start p-4 rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#111827] hover:border-[#0f766e] dark:hover:border-teal-400 hover:shadow-sm transition-all space-y-1 cursor-pointer disabled:opacity-50"
                >
                  <div className="font-bold text-xs text-slate-900 dark:text-white">{sc.title}</div>
                  <div className="text-[11px] font-semibold text-[#0f766e] dark:text-teal-400">{sc.sub}</div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">{sc.hint}</div>
                </button>
              ))}
            </div>
          </div>

          {activeSim && (
            <Card className="p-6 space-y-4 border-2 border-slate-900 dark:border-slate-700">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
                <div className="space-y-0.5">
                  <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase">
                    {tr("2. Inspectez les en-têtes techniques et le message", "2. Inspect technical headers & message content")}
                  </div>
                  <h4 className="font-bold text-base text-slate-900 dark:text-white">
                    {activeSim.subject.replace("[PRIVACYGUARD-SIMULATION] ", "").trim()}
                  </h4>
                </div>
                {activeSim.status === "delivered" || activeSim.status === "opened" ? (
                  <Badge variant="amber">{tr("En attente de votre verdict", "Awaiting your verdict")}</Badge>
                ) : activeSim.verdict_correct ? (
                  <Badge variant="emerald">{tr("Verdict exact ✓", "Correct verdict ✓")}</Badge>
                ) : (
                  <Badge variant="rose">{tr("Erreur d'analyse ✗", "Incorrect verdict ✗")}</Badge>
                )}
              </div>

              {/* Technical Email / Header Inspection Strip */}
              <div className="rounded-xl bg-slate-100/80 dark:bg-slate-950/70 border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-1.5 font-mono">
                <div>
                  <strong className="text-slate-600 dark:text-slate-400 font-sans">{tr("De (From) :", "From:")} </strong>
                  <span className="text-slate-900 dark:text-slate-100 break-all">{activeSim.sender || activeSim.fictional_brand}</span>
                </div>
                {activeSim.reply_to && (
                  <div>
                    <strong className="text-slate-600 dark:text-slate-400 font-sans">Reply-To : </strong>
                    <span className="text-slate-900 dark:text-slate-100 break-all">{activeSim.reply_to}</span>
                  </div>
                )}
                {activeSim.auth_header && (
                  <div>
                    <strong className="text-slate-600 dark:text-slate-400 font-sans">{tr("Authentification :", "Auth headers:")} </strong>
                    <span className="text-slate-900 dark:text-slate-100">{activeSim.auth_header}</span>
                  </div>
                )}
                {activeSim.preview_url && (
                  <div>
                    <strong className="text-slate-600 dark:text-slate-400 font-sans">{tr("Lien inspecté :", "Destination URL:")} </strong>
                    <span className="text-slate-900 dark:text-slate-100 break-all">{activeSim.preview_url}</span>
                  </div>
                )}
              </div>

              <pre className="text-xs sm:text-sm whitespace-pre-wrap bg-slate-50 dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-700 font-sans text-slate-800 dark:text-slate-200 leading-relaxed">
                {activeSim.body_text.replace("[PRIVACYGUARD-SIMULATION]\n", "").replace("[PRIVACYGUARD-SIMULATION]", "").trim()}
              </pre>

              {activeSim.status === "delivered" || activeSim.status === "opened" ? (
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <button
                    type="button"
                    onClick={() => recordSimDecision(activeSim.id, "reported")}
                    className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer shadow-sm"
                  >
                    <Flag className="w-4 h-4" />
                    {tr("Signaler comme Phishing", "Report as Phishing")}
                  </button>
                  <button
                    type="button"
                    onClick={() => recordSimDecision(activeSim.id, "trusted")}
                    className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold cursor-pointer shadow-sm"
                  >
                    <ShieldCheck className="w-4 h-4" />
                    {tr("Message Légitime (Sûr)", "Legitimate (Safe Message)")}
                  </button>
                </div>
              ) : (() => {
                const isPhishing = Boolean(activeSim.is_phishing);
                const correct = Boolean(activeSim.verdict_correct);
                const headline = isPhishing
                  ? correct
                    ? tr("Bravo ! Tentative de phishing correctement repérée.", "Well done! You accurately spotted this phishing attack.")
                    : tr("Piège manqué : ce message était une attaque de phishing.", "Missed phishing trap: this message was malicious.")
                  : correct
                    ? tr("Bravo ! Vous avez correctement validé ce message légitime.", "Well done! You accurately recognized this message as legitimate.")
                    : tr("Fausse alerte : ce message était en réalité légitime et authentifié.", "False positive: this message was actually legitimate and safe.");

                return (
                  <div
                    className={`p-4 rounded-2xl border space-y-3 ${
                      correct
                        ? "bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800"
                        : "bg-amber-50 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800"
                    }`}
                  >
                    <div className="flex items-center gap-2 font-bold text-sm text-slate-900 dark:text-white">
                      {correct ? (
                        <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                      ) : (
                        <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0" />
                      )}
                      {headline}
                    </div>

                    <ul className="space-y-1 text-xs text-slate-800 dark:text-slate-200">
                      {activeSim.clues.map((clue, idx) => (
                        <li key={idx}>• {clue}</li>
                      ))}
                    </ul>

                    <div className="pt-1 flex flex-wrap gap-4">
                      <button
                        type="button"
                        onClick={launchRandomChallenge}
                        className="inline-flex items-center gap-1 text-xs font-bold text-[#0f766e] dark:text-teal-400 hover:underline cursor-pointer"
                      >
                        <Shuffle className="w-3.5 h-3.5" />
                        {tr("Passer au défi suivant", "Try next challenge")}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setTab("courses");
                          setSelectedModule("fraud_inspector");
                          setActiveLessonId(isPhishing ? "lesson-phishing-02" : "lesson-phishing-01");
                        }}
                        className="inline-flex items-center gap-1 text-xs font-bold text-slate-600 dark:text-slate-300 hover:underline cursor-pointer"
                      >
                        {tr("Voir le cours sur l'inspection d'en-têtes", "Review Header Inspection lesson")}
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })()}

              {simInbox.length > 1 && (
                <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-semibold text-slate-500 dark:text-slate-400">{tr("Récents :", "Recent:")}</span>
                  {simInbox.slice(0, 6).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setActiveSimId(item.id)}
                      className={`px-2.5 py-1 rounded-lg border cursor-pointer ${
                        item.id === activeSim.id
                          ? "bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 border-slate-900"
                          : "bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700"
                      }`}
                    >
                      {item.fictional_brand}
                    </button>
                  ))}
                </div>
              )}
            </Card>
          )}
        </div>
      )}

      {/* TAB 2: HYBRID RAG AI TUTOR ASSISTANT */}
      {tab === "assistant" && (
        <Card className="p-6 space-y-5 max-w-4xl">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-bold text-base text-slate-900 dark:text-white flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-[#0f766e] dark:text-teal-400" />
                {tr("Assistant Tuteur Vie Privée", "Privacy Tutor Assistant")}
              </h3>
            </div>
            {ragHistory.length > 0 && (
              <button
                type="button"
                onClick={() => setRagHistory([])}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 cursor-pointer"
              >
                {tr("Effacer l'historique", "Clear history")}
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            {starterQuestions.map((sq) => (
              <button
                key={sq}
                type="button"
                disabled={asking}
                onClick={() => askQuestion(sq)}
                className="px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-teal-50 dark:hover:bg-teal-950/60 hover:text-[#0f766e] dark:hover:text-teal-300 text-xs font-medium text-slate-700 dark:text-slate-200 transition-colors cursor-pointer text-start disabled:opacity-50"
              >
                {sq}
              </button>
            ))}
          </div>

          {ragHistory.length > 0 && (
            <div className="space-y-4 max-h-[520px] overflow-y-auto pe-1">
              {ragHistory.map((item) => {
                const ans = item.response;
                const isOllama = ans.mode?.startsWith("ollama_rag");
                return (
                  <div key={item.id} className="space-y-2.5">
                    <div className="flex justify-end">
                      <div className="bg-[#0f1722] dark:bg-teal-600 text-white text-xs sm:text-sm px-4 py-2.5 rounded-2xl rounded-ee-sm max-w-[85%]">
                        {item.question}
                      </div>
                    </div>

                    <div
                      className={`p-4 rounded-2xl rounded-ss-sm border text-sm space-y-3 ${
                        ans.out_of_scope
                          ? "bg-amber-50 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800"
                          : "bg-teal-50/60 dark:bg-teal-950/30 border-teal-200 dark:border-teal-800"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <Badge variant={ans.out_of_scope ? "amber" : isOllama ? "emerald" : "slate"}>
                          {ans.out_of_scope
                            ? tr("Hors périmètre", "Out of scope")
                            : isOllama
                            ? tr("Assistant IA sourcé", "Grounded AI Assistant")
                            : tr("Base documentaire PrivacyGuard", "PrivacyGuard Knowledge Base")}
                        </Badge>
                        {typeof ans.confidence === "number" && !ans.out_of_scope && (
                          <span className="font-semibold text-slate-500 dark:text-slate-400">
                            {tr("Pertinence", "Confidence")} : {Math.round(ans.confidence * 100)}%
                          </span>
                        )}
                      </div>

                      <p className="whitespace-pre-wrap text-slate-800 dark:text-slate-100 leading-relaxed text-xs sm:text-sm">{ans.answer}</p>

                      {ans.citations.length > 0 && (
                        <div className="pt-2 border-t border-teal-200/80 dark:border-teal-800 space-y-1.5">
                          <div className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                            {tr("Sources & cours associés :", "Sources & linked courses:")}
                          </div>
                          <div className="flex flex-wrap gap-2 text-xs">
                            {ans.citations.map((c) => (
                              <div
                                key={c.title}
                                className="inline-flex flex-wrap items-center gap-2 px-2.5 py-1.5 rounded-xl bg-white dark:bg-slate-900 border border-teal-200 dark:border-teal-800"
                              >
                                <span className="font-semibold text-slate-800 dark:text-slate-100">{c.title}</span>
                                {c.lesson_id && (
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setTab("courses");
                                      setSelectedModule("all");
                                      setActiveLessonId(c.lesson_id!);
                                    }}
                                    className="text-[#0f766e] dark:text-teal-400 hover:underline font-bold cursor-pointer"
                                  >
                                    {tr("Ouvrir la leçon", "Open lesson")}
                                  </button>
                                )}
                                <a
                                  href={c.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 text-slate-500 dark:text-slate-400 hover:text-[#0f766e] hover:underline"
                                >
                                  {c.source_name} <ExternalLink className="w-3 h-3" />
                                </a>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <form onSubmit={askTutor} className="flex flex-col sm:flex-row gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
            <input
              type="text"
              required
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={tr("Posez votre question ici...", "Type your question here...")}
              className="flex-1 px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-sm"
            />
            <button
              type="submit"
              disabled={asking}
              className="px-5 py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 disabled:opacity-60 text-white dark:text-slate-950 text-sm font-bold cursor-pointer"
            >
              {asking ? tr("Recherche...", "Searching...") : tr("Demander", "Ask")}
            </button>
          </form>
        </Card>
      )}

      {/* TAB 3: PROGRESS BY PRIVACYGUARD SECTION */}
      {tab === "progress" && data && (
        <div className="space-y-5">
          <div className="grid md:grid-cols-3 gap-4">
            <Card className="p-5 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                {tr("Avancement global", "Overall progress")}
              </div>
              <div className="flex items-baseline justify-between">
                <span className="text-3xl font-extrabold text-slate-900 dark:text-white">{progressPct}%</span>
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  {data.completed_count} / {data.total_lessons} {tr("leçons", "lessons")}
                </span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-[#0f766e] dark:bg-teal-400 rounded-full transition-all" style={{ width: `${progressPct}%` }} />
              </div>
            </Card>

            <Card className="p-5 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                {tr("Certificat de maîtrise", "Mastery certificate")}
              </div>
              {data.certificate_eligible ? (
                <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 font-bold text-sm pt-1">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                  {tr("Certificat débloqué !", "Certificate unlocked!")}
                </div>
              ) : (
                <>
                  <div className="text-sm font-bold text-slate-900 dark:text-white">
                    {tr(
                      `Encore ${Math.max(0, 5 - data.completed_count)} quiz validé(s)`,
                      `${Math.max(0, 5 - data.completed_count)} more quiz(zes) needed`
                    )}
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {tr("Validez 5 leçons au total pour obtenir votre certificat.", "Complete 5 lessons overall to unlock your certificate.")}
                  </p>
                </>
              )}
            </Card>

            {nextLesson && (
              <Card className="p-5 border-teal-200 dark:border-teal-800 bg-teal-50/40 dark:bg-teal-950/30 flex flex-col justify-between gap-3">
                <div className="space-y-1">
                  <div className="text-xs font-semibold uppercase tracking-wide text-[#0f766e] dark:text-teal-400">
                    {tr("Prochaine leçon conseillée", "Recommended next")}
                  </div>
                  <div className="text-sm font-bold text-slate-900 dark:text-white line-clamp-2">{nextLesson.title}</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setTab("courses");
                    setSelectedModule("all");
                    setActiveLessonId(nextLesson.id);
                  }}
                  className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0f766e] dark:text-teal-400 hover:underline cursor-pointer w-fit"
                >
                  {tr("Reprendre ici", "Continue here")} <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </Card>
            )}
          </div>

          <div className="grid lg:grid-cols-3 gap-4">
            <Card className="lg:col-span-2 p-5 space-y-4">
              <h3 className="font-bold text-sm text-slate-900 dark:text-white">
                {tr("Progression par parcours applicatif", "Progress by App Track")}
              </h3>
              <div className="space-y-3">
                {(data.modules || []).map((m) => {
                  const modLessons = data.lessons.filter((l) => l.module_key === m.key);
                  const modDone = modLessons.filter((l) => completedSet.has(l.id)).length;
                  const pct = modLessons.length > 0 ? Math.round((modDone / modLessons.length) * 100) : 0;
                  return (
                    <div key={m.key} className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-800 dark:text-slate-100">{m.label}</span>
                        <div className="flex items-center gap-3">
                          <span className="text-slate-500 dark:text-slate-400">
                            {modDone}/{modLessons.length}
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedModule(m.key);
                              setActiveLessonId(null);
                              setTab("courses");
                            }}
                            className="text-[#0f766e] dark:text-teal-400 hover:underline font-bold cursor-pointer"
                          >
                            {tr("Voir", "Open")} →
                          </button>
                        </div>
                      </div>
                      <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${pct === 100 ? "bg-emerald-500" : "bg-[#0f766e] dark:bg-teal-400"}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>

            <Card className="p-5 space-y-3">
              <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                <Award className="w-4 h-4 text-amber-500" /> {tr("Mes badges", "My badges")}
              </h3>
              <div className="flex flex-wrap gap-2">
                {data.badges.length > 0 ? (
                  data.badges.map((b) => (
                    <Badge key={b} variant="amber">
                      {b}
                    </Badge>
                  ))
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                    {tr(
                      "Réussissez un premier quiz dans « Parcours & Cours » pour débloquer vos badges.",
                      "Pass your first quiz in 'Tracks & Courses' to start earning badges."
                    )}
                  </p>
                )}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

export default function WrappedTutorPage() {
  return (
    <CWorkspaceShell>
      <TutorPage />
    </CWorkspaceShell>
  );
}
