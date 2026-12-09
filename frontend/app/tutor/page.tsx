"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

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
  SlidersHorizontal,
  ShieldAlert,
} from "lucide-react";
import { apiFetch, TutorCatalogue } from "@/lib/api-client";
import { Badge, Card, useToast } from "@/components/ui";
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

interface SimSettings {
  consent_granted: boolean;
  paused: boolean;
  allowed_attributes: string[];
  preferred_channel: string;
  window_start_hour: number;
  window_end_hour: number;
  age_verified: boolean;
  ethics_protocol_signed: boolean;
}

interface SimMessage {
  id: string;
  scenario_type: string;
  difficulty: number;
  channel: string;
  subject: string;
  body_text: string;
  fictional_brand: string;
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

type TutorTab = "courses" | "assistant" | "progress";

function TutorPage() {
  const { locale, tr } = useI18n();
  const { pushToast } = useToast();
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

  // Phishing Training Lab state
  const [simSettings, setSimSettings] = useState<SimSettings | null>(null);
  const [simInbox, setSimInbox] = useState<SimMessage[]>([]);
  const [simStats, setSimStats] = useState<SimStats | null>(null);
  const [activeSimId, setActiveSimId] = useState<string | null>(null);
  const [simOpenedAt, setSimOpenedAt] = useState<number>(Date.now());
  const [showSimPrivacy, setShowSimPrivacy] = useState(false);
  const [launchingSim, setLaunchingSim] = useState(false);

  const loadSimulation = async () => {
    try {
      const [st, box] = await Promise.all([
        apiFetch<SimSettings>("/api/v1/simulation/settings"),
        apiFetch<{ messages: SimMessage[]; stats: SimStats }>("/api/v1/simulation/inbox"),
      ]);
      setSimSettings(st);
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
        setSelectedModule("legal");
        setShowDpiaTable(true);
      } else if (qTab === "training" || qTab === "simulation") {
        setTab("courses");
        setSelectedModule("simulation");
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
      await loadCatalogue();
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

  const activateTraining = async () => {
    try {
      if (simSettings && !simSettings.ethics_protocol_signed) {
        await apiFetch("/api/v1/compliance/gates/G9/sign", {
          method: "POST",
          body: JSON.stringify({ signer_name: "Apprenant / Superviseur", status: "signed" }),
        });
      }
      await apiFetch("/api/v1/simulation/settings", {
        method: "POST",
        body: JSON.stringify({
          consent_granted: true,
          paused: false,
          allowed_attributes: simSettings?.allowed_attributes?.length ? simSettings.allowed_attributes : ["full_name", "city"],
          preferred_channel: "in_app",
          window_start_hour: 8,
          window_end_hour: 20,
        }),
      });
      pushToast(tr("Entraînement Phishing activé ! Choisissez un scénario ci-dessous.", "Phishing training enabled! Pick a scenario below."), "success");
      await loadSimulation();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Activation impossible", "Activation failed"), "error");
    }
  };

  const updateSimPatch = async (patch: Partial<SimSettings>) => {
    if (!simSettings) return;
    const next = { ...simSettings, ...patch };
    await apiFetch("/api/v1/simulation/settings", {
      method: "POST",
      body: JSON.stringify({
        consent_granted: next.consent_granted,
        paused: next.paused,
        allowed_attributes: next.allowed_attributes,
        preferred_channel: next.preferred_channel || "in_app",
        window_start_hour: next.window_start_hour ?? 8,
        window_end_hour: next.window_end_hour ?? 20,
      }),
    });
    setSimSettings(next);
    pushToast(tr("Préférences enregistrées", "Preferences saved"), "success");
  };

  const launchScenario = async (scenarioType: string) => {
    setLaunchingSim(true);
    try {
      const created = await apiFetch<{ id: string }>("/api/v1/simulation/launch", {
        method: "POST",
        body: JSON.stringify({
          scenario_type: scenarioType,
          difficulty: 2,
          channel: "in_app",
          allowed_attribute_types: simSettings?.allowed_attributes || ["full_name", "city"],
          bypass_weekly_cap_for_test: true,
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

  const recordSimDecision = async (id: string, event: "reported" | "clicked") => {
    const delaySec = Math.max(1, Math.round((Date.now() - simOpenedAt) / 1000));
    await apiFetch(`/api/v1/simulation/${id}/event`, {
      method: "POST",
      body: JSON.stringify({ event, reaction_delay_seconds: delaySec }),
    });
    await loadSimulation();
  };

  const resetTrainingData = async () => {
    await apiFetch("/api/v1/simulation/stop-and-purge", { method: "DELETE" });
    setActiveSimId(null);
    setShowSimPrivacy(false);
    pushToast(tr("Historique d'entraînement supprimé", "Training history deleted"), "success");
    await loadSimulation();
  };

  const progressPct = data && data.total_lessons > 0 ? Math.round((data.completed_count / data.total_lessons) * 100) : 0;

  const starterQuestions = [
    tr("Quelle est la différence entre une Lettre RGPD et un Signalement ?", "What is the difference between a GDPR Letter and a Report?"),
    tr("Que faire après 30 jours sans réponse à une lettre RGPD ?", "What should I do after 30 days with no reply to a GDPR letter?"),
    tr("Comment envoyer réellement un dossier à l'INPDP ?", "How do I actually submit a dossier to INPDP?"),
    tr("Quelle est la différence entre Passkey et SMS pour la MFA ?", "What is the difference between Passkey and SMS for MFA?"),
  ];

  return (
    <div className="space-y-6">
      {/* Compact Hero Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="check-title flex items-center gap-2.5">
            <GraduationCap className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
            {tr("Tuteur Vie Privée & Droits Numériques", "Privacy Tutor & Digital Rights")}
          </h1>
          <p className="check-intro !mb-0">
            {tr(
              "Apprenez à votre rythme par module, maîtrisez vos droits RGPD et posez vos questions à l'assistant.",
              "Learn module by module at your own pace, master your GDPR rights, and ask the assistant."
            )}
          </p>
        </div>

        {data && (
          <div className="flex items-center gap-3 bg-white border border-slate-200 rounded-2xl px-4 py-2.5 shadow-sm shrink-0">
            <div className="space-y-1 min-w-[140px]">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                <span>{tr("Progression", "Progress")}</span>
                <span className="text-indigo-600">
                  {data.completed_count}/{data.total_lessons}
                </span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                <div className="h-full bg-indigo-600 rounded-full transition-all" style={{ width: `${progressPct}%` }} />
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

      {/* Clean 3-Tab Workspace Navigation */}
      <div className="flex flex-wrap gap-1.5 bg-slate-200/70 p-1.5 rounded-2xl w-fit">
        {(
          [
            { id: "courses", label: tr("Cours par module", "Module Courses"), icon: BookOpen },
            { id: "assistant", label: tr("Assistant IA", "AI Assistant"), icon: MessageSquare },
            { id: "progress", label: tr("Mon Parcours", "My Progress"), icon: Award },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
                active ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Icon className={`w-4 h-4 ${active ? "text-indigo-600" : ""}`} />
              {item.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: MODULE COURSES + FOCUSED READER */}
      {tab === "courses" && (
        <div className="space-y-5">
          {activeLesson ? (
            <Card className="p-6 sm:p-8 space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
                <button
                  type="button"
                  onClick={() => setActiveLessonId(null)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 cursor-pointer"
                >
                  <ArrowLeft className="w-4 h-4" /> {tr("Retour aux cours", "Back to courses")}
                </button>

                <div className="flex items-center gap-2 flex-wrap">
                  {activeLesson.module_label && <Badge variant="slate">{activeLesson.module_label}</Badge>}
                  <Badge variant="indigo">{activeLesson.level}</Badge>
                  <span className="text-xs text-slate-500">{activeLesson.duration_minutes} min</span>
                  {completedSet.has(activeLesson.id) && (
                    <Badge variant="emerald">
                      <CheckCircle2 className="w-3.5 h-3.5" /> {tr("Validé", "Completed")}
                    </Badge>
                  )}
                </div>
              </div>

              <div className="space-y-4 max-w-3xl">
                <h3 className="text-xl font-extrabold text-slate-900">{activeLesson.title}</h3>
                <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-line">{activeLesson.content_md}</p>

                {activeLesson.key_points && activeLesson.key_points.length > 0 && (
                  <div className="rounded-2xl bg-indigo-50/60 border border-indigo-100 p-4 space-y-2">
                    <div className="text-xs font-bold uppercase tracking-wide text-indigo-900">
                      {tr("Points clés à retenir", "Key takeaways")}
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-700">
                      {activeLesson.key_points.map((kp, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="text-indigo-600 font-bold">•</span>
                          <span>{kp}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {activeLesson.quiz.length > 0 && (() => {
                const picks = selectedAnswers[activeLesson.id] || {};
                const answeredCount = Object.keys(picks).length;
                const totalQ = activeLesson.quiz.length;
                const fb = quizFeedback[activeLesson.id];

                return (
                  <div className="rounded-2xl bg-slate-50 border border-slate-200 p-5 space-y-5 max-w-3xl">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
                        {tr(
                          `Quiz de validation (${totalQ} questions)`,
                          `Validation quiz (${totalQ} questions)`
                        )}
                      </div>
                      <span className="text-[11px] font-semibold text-slate-500">
                        {answeredCount}/{totalQ} {tr("répondues", "answered")}
                      </span>
                    </div>

                    <div className="space-y-4">
                      {activeLesson.quiz.map((q, qIdx) => {
                        const selectedOpt = picks[qIdx];
                        const detail = fb?.details?.find((d) => d.question_index === qIdx);
                        const explanationText = detail?.explanation || q.explanation;

                        return (
                          <div key={qIdx} className="rounded-xl bg-white border border-slate-200 p-4 space-y-2.5">
                            <div className="flex items-start justify-between gap-2">
                              <div className="text-sm font-bold text-slate-900">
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
                                    className={`flex items-center justify-between gap-2 w-full text-start px-3.5 py-2 rounded-xl border text-xs font-medium transition-colors cursor-pointer ${
                                      isRightAnswer
                                        ? "border-emerald-500 bg-emerald-50 text-emerald-950 font-semibold"
                                        : isWrongPick
                                        ? "border-rose-400 bg-rose-50 text-rose-950"
                                        : isPicked
                                        ? "border-indigo-600 bg-indigo-50 text-indigo-950 font-semibold"
                                        : "border-slate-200 bg-white hover:border-indigo-400 hover:bg-indigo-50/30 text-slate-800"
                                    }`}
                                  >
                                    <span>{opt}</span>
                                    {isPicked && !detail && (
                                      <span className="text-[11px] text-indigo-600 font-bold">●</span>
                                    )}
                                  </button>
                                );
                              })}
                            </div>

                            {fb && explanationText && (
                              <div
                                className={`text-xs px-3 py-2 rounded-lg border ${
                                  detail?.correct
                                    ? "bg-emerald-50/70 border-emerald-200 text-emerald-900"
                                    : "bg-slate-50 border-slate-200 text-slate-700"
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
                        className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white text-xs font-semibold cursor-pointer shadow-sm"
                      >
                        {tr("Valider mes réponses", "Submit answers")}
                      </button>
                      {answeredCount < totalQ && (
                        <span className="text-[11px] text-slate-500">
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
                            ? "bg-emerald-100 text-emerald-900"
                            : "bg-amber-100 text-amber-900"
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

              <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-slate-100">
                <div className="flex flex-wrap items-center gap-4 text-xs">
                  <a
                    href={activeLesson.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline"
                  >
                    {tr("Source", "Source")}: {activeLesson.source_name} <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                  {activeLesson.module_key === "simulation" ? (
                    <button
                      type="button"
                      onClick={() => {
                        setActiveLessonId(null);
                        setSelectedModule("simulation");
                      }}
                      className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:underline cursor-pointer"
                    >
                      {tr("Passer au simulateur de phishing", "Open phishing simulator")}{" "}
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  ) : (
                    activeLesson.module_href && (
                      <Link
                        href={activeLesson.module_href}
                        className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:underline"
                      >
                        {tr("Pratiquer dans le module", "Practice in module")} <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    )
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={activeIndex <= 0}
                    onClick={() => activeIndex > 0 && setActiveLessonId(filteredLessons[activeIndex - 1].id)}
                    className="px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold disabled:opacity-40 hover:bg-slate-50 cursor-pointer"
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
                    className="px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-semibold disabled:opacity-40 hover:bg-slate-800 cursor-pointer"
                  >
                    {tr("Suivant", "Next")} →
                  </button>
                </div>
              </div>
            </Card>
          ) : (
            <>
              {/* Clean Single Filter Bar */}
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 bg-white p-3.5 rounded-2xl border border-slate-200 shadow-sm">
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => setSelectedModule("all")}
                    className={`px-3 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition-colors ${
                      selectedModule === "all" ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                    }`}
                  >
                    {tr("Tous les modules", "All modules")}
                  </button>
                  {data?.modules?.map((m) => (
                    <button
                      key={m.key}
                      type="button"
                      onClick={() => setSelectedModule(m.key)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition-colors ${
                        selectedModule === m.key
                          ? "bg-indigo-600 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>

                <div className="relative shrink-0">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute start-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder={tr("Rechercher un cours...", "Search courses...")}
                    className="ps-8 pe-3 py-1.5 rounded-xl border border-slate-200 text-xs w-52 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              </div>

              {/* Contextual Module Guide (shown cleanly for Letters, Reports, or Legal modules) */}
              {selectedModule === "letters" && (
                <Card className="p-5 border-indigo-200 bg-indigo-50/40 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="space-y-1.5 max-w-3xl">
                    <div className="font-bold text-sm text-indigo-950 flex items-center gap-2">
                      <FileText className="w-4 h-4 text-indigo-600" />
                      {tr("Mémo : Lettre RGPD & Délai légal de 30 jours", "Quick Guide: GDPR Letter & 30-Day Deadline")}
                    </div>
                    <p className="text-xs text-slate-700 leading-relaxed">
                      {tr(
                        "La lettre s'adresse directement au DPO du site (effacement Art. 17, accès, rectification, opposition ou Loi 2004-63). Dès l'envoi, le destinataire dispose de 30 jours pour traiter votre demande ; utilisez « Vérifier sur le site source » pour contrôler la page, et si le délai expire sans réponse, escaladez vers Signalements.",
                        "The letter targets the website's DPO directly (erasure Art. 17, access, rectification, objection or Law 2004-63). Once sent, the recipient has 30 days to act; use 'Check source page' to verify the link, and escalate to Reports if it expires unanswered."
                      )}
                    </p>
                  </div>
                  <Link
                    href="/letters"
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shrink-0"
                  >
                    {tr("Ouvrir Lettres RGPD", "Open GDPR Letters")} <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                </Card>
              )}

              {selectedModule === "reports" && (
                <Card className="p-5 border-rose-200 bg-rose-50/40 space-y-4">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <div className="font-bold text-sm text-rose-950 flex items-center gap-2">
                        <FolderLock className="w-4 h-4 text-rose-600" />
                        {tr("Mémo : Signalements, 6 Cas d'Usage & Envoi INPDP", "Quick Guide: Reports, 6 Cases & INPDP Submission")}
                      </div>
                      <p className="text-xs text-slate-700 mt-0.5">
                        {tr(
                          "À utiliser en urgence directe ou après expiration des 30 jours d'une lettre. Copiez, téléchargez (.txt) ou envoyez par Email / Portail officiel.",
                          "Use for urgent cases or after a letter's 30-day deadline expires. Copy, download (.txt), or send via Email / Official Portal."
                        )}
                      </p>
                    </div>
                    <Link
                      href="/reports"
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shrink-0"
                    >
                      {tr("Ouvrir Signalements", "Open Reports")} <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  </div>

                  <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs text-slate-700">
                    <div className="p-2.5 rounded-xl bg-white/80 border border-rose-100">
                      <strong>{tr("1. Escalade post-30j :", "1. Post-30d escalation:")}</strong> {tr("lettre expirée → INPDP / CNIL", "expired letter → INPDP / CNIL")}
                    </div>
                    <div className="p-2.5 rounded-xl bg-white/80 border border-rose-100">
                      <strong>{tr("2. Usurpation :", "2. Impersonation:")}</strong> {tr("faux profil → Meta / Google / Cybercriminalité", "fake profile → Meta / Google / Cybercrime")}
                    </div>
                    <div className="p-2.5 rounded-xl bg-white/80 border border-rose-100">
                      <strong>{tr("3. Contenu intime :", "3. Intimate content:")}</strong> {tr("retrait prioritaire immédiat", "immediate priority takedown")}
                    </div>
                    <div className="p-2.5 rounded-xl bg-white/80 border border-rose-100">
                      <strong>{tr("4. Cyberharcèlement :", "4. Harassment:")}</strong> {tr("noter URL & faits avant blocage", "note URL & facts before blocking")}
                    </div>
                    <div className="p-2.5 rounded-xl bg-white/80 border border-rose-100">
                      <strong>{tr("5. Fuite de données :", "5. Data breach:")}</strong> {tr("compromission → INPDP / TunCERT", "breach → INPDP / TunCERT")}
                    </div>
                    <div className="p-2.5 rounded-xl bg-white/80 border border-rose-100">
                      <strong>{tr("6. Fraude / Phishing :", "6. Fraud / Phishing:")}</strong> {tr("escroquerie → TunCERT / Google", "scam → TunCERT / Google")}
                    </div>
                  </div>

                  <div className="rounded-xl bg-emerald-50/80 border border-emerald-200 p-3 text-xs text-slate-700">
                    <strong className="text-emerald-950">
                      {tr("Envoi réel à l'INPDP :", "Real submission to INPDP:")}
                    </strong>{" "}
                    {tr(
                      "cliquez sur « Copier le texte », « Télécharger .txt » ou « Envoyer par Email » (contact@inpdp.nat.tn), ou utilisez « Ouvrir le portail officiel » (https://www.inpdp.nat.tn/).",
                      "click 'Copy text', 'Download .txt', or 'Send via Email' (contact@inpdp.nat.tn), or use 'Open official portal' (https://www.inpdp.nat.tn/)."
                    )}
                  </div>
                </Card>
              )}

              {selectedModule === "legal" && legalTraining && (
                <div id="legal-training">
                  <Card className="p-5 space-y-4">
                  <button
                    type="button"
                    onClick={() => setShowDpiaTable(!showDpiaTable)}
                    className="w-full flex items-center justify-between text-start cursor-pointer"
                  >
                    <div className="flex items-center gap-2">
                      <Scale className="w-4 h-4 text-indigo-600" />
                      <div>
                        <h3 className="font-bold text-sm text-slate-900">
                          {tr("Cartographie Légale & Registre de Traitements (DPIA)", "Legal Mapping & Processing Register (DPIA)")}
                        </h3>
                        <p className="text-xs text-slate-500 mt-0.5">
                          {tr("RGPD, Loi 2004-63, Décret-loi 2022-54 et durées de conservation par module.", "GDPR, Law 2004-63, Decree-Law 2022-54 and per-module retention.")}
                        </p>
                      </div>
                    </div>
                    {showDpiaTable ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
                  </button>

                  {showDpiaTable && (
                    <div className="space-y-4 pt-2 border-t border-slate-100">
                      <div className="grid md:grid-cols-2 gap-3">
                        {legalTraining.legal_mapping.map((lm) => (
                          <div key={lm.framework} className="p-3 rounded-xl border border-slate-200 bg-slate-50/70">
                            <div className="flex items-center justify-between">
                              <span className="font-bold text-xs text-slate-900">{lm.framework}</span>
                              <Badge variant="emerald">{lm.status}</Badge>
                            </div>
                            <p className="text-xs text-slate-600 mt-1">{lm.articles}</p>
                          </div>
                        ))}
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs text-start">
                          <thead className="bg-slate-50 text-slate-600">
                            <tr>
                              <th className="p-2">{tr("Module", "Module")}</th>
                              <th className="p-2">{tr("Finalité", "Purpose")}</th>
                              <th className="p-2">{tr("Base légale", "Legal basis")}</th>
                              <th className="p-2">{tr("Conservation", "Retention")}</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {legalTraining.processing_register.map((row) => (
                              <tr key={row.id}>
                                <td className="p-2 font-semibold">{row.module}</td>
                                <td className="p-2">{row.purpose}</td>
                                <td className="p-2">{row.legal_basis}</td>
                                <td className="p-2 text-slate-600">{row.retention}</td>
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

              {/* Spacious Summary Grid */}
              <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
                {filteredLessons.map((l) => {
                  const done = completedSet.has(l.id);
                  return (
                    <Card
                      key={l.id}
                      className="p-5 flex flex-col justify-between gap-4 hover:border-indigo-300 transition-all"
                    >
                      <div className="space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          {l.module_label ? <Badge variant="slate">{l.module_label}</Badge> : <span />}
                          <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                            <span>{l.duration_minutes} min</span>
                            {done && <CheckCircle2 className="w-4 h-4 text-emerald-600" aria-label={tr("Validé", "Completed")} />}
                          </div>
                        </div>
                        <h4 className="font-bold text-sm text-slate-900 leading-snug">{l.title}</h4>
                        <p className="text-xs text-slate-600 line-clamp-2 leading-relaxed">{l.summary}</p>
                      </div>

                      <div className="flex items-center justify-between pt-3 border-t border-slate-100">
                        <span className="text-[11px] font-medium capitalize text-slate-500">{l.level}</span>
                        <button
                          type="button"
                          onClick={() => setActiveLessonId(l.id)}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
                        >
                          {done ? tr("Revoir le cours", "Review lesson") : tr("Lire & Quiz", "Read & Quiz")}{" "}
                          <ArrowRight className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </Card>
                  );
                })}
              </div>

              {/* EMBEDDED PHISHING TRAINING LAB INSIDE ENTRAÎNEMENT PHISHING MODULE */}
              {selectedModule === "simulation" && (
                <div className="space-y-5 pt-4 border-t border-slate-200">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="space-y-0.5">
                      <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
                        <MailWarning className="w-5 h-5 text-indigo-600" />
                        {tr("Laboratoire pratique : simulateur d'hameçonnage", "Hands-on Lab: Phishing Simulator")}
                      </h3>
                      <p className="text-xs text-slate-600">
                        {tr(
                          "Mettez immédiatement en pratique les cours ci-dessus sur 8 scénarios réalistes (100 % sans risque, zéro donnée collectée).",
                          "Apply the lessons above immediately across 8 realistic phishing scenarios (100% safe, zero data collected)."
                        )}
                      </p>
                    </div>

                    {simSettings && (
                      <button
                        type="button"
                        onClick={() => setShowSimPrivacy(!showSimPrivacy)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                      >
                        <SlidersHorizontal className="w-3.5 h-3.5" /> {tr("Confidentialité & Arrêt", "Privacy & Reset")}
                      </button>
                    )}
                  </div>

                  {/* Compact Metrics */}
                  <div className="grid grid-cols-3 gap-3 max-w-xl">
                    <Card className="p-3.5">
                      <div className="text-[11px] font-semibold text-slate-500">{tr("Exercices", "Drills")}</div>
                      <div className="text-xl font-extrabold text-slate-900">{simStats?.total ?? 0}</div>
                    </Card>
                    <Card className="p-3.5">
                      <div className="text-[11px] font-semibold text-slate-500">{tr("Taux détection", "Detection rate")}</div>
                      <div className="text-xl font-extrabold text-emerald-600">{simStats?.detection_rate ?? 0}%</div>
                    </Card>
                    <Card className="p-3.5">
                      <div className="text-[11px] font-semibold text-slate-500">{tr("Réflexe moyen", "Avg reaction")}</div>
                      <div className="text-xl font-extrabold text-indigo-600">
                        {simStats?.avg_reaction_seconds ? `${simStats.avg_reaction_seconds}s` : "—"}
                      </div>
                    </Card>
                  </div>

                  {showSimPrivacy && simSettings && (
                    <Card className="p-5 space-y-4 bg-slate-50/70">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <div className="text-sm font-bold text-slate-900">{tr("Contrôle de votre vie privée", "Your privacy controls")}</div>
                          <p className="text-xs text-slate-600">
                            {tr("Choisissez quelles infos fictives peuvent apparaître dans les faux messages, ou effacez vos exercices.", "Choose which synthetic details may appear in drills, or erase your drills.")}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={resetTrainingData}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> {tr("Tout supprimer & arrêter", "Delete all & stop")}
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {[
                          { key: "full_name", label: tr("Nom", "Name") },
                          { key: "city", label: tr("Ville", "City") },
                          { key: "employer", label: tr("Employeur", "Employer") },
                          { key: "school", label: tr("École", "School") },
                          { key: "phone", label: tr("Téléphone", "Phone") },
                        ].map((attr) => {
                          const active = simSettings.allowed_attributes.includes(attr.key);
                          return (
                            <button
                              key={attr.key}
                              type="button"
                              onClick={() => {
                                const cur = simSettings.allowed_attributes;
                                const next = active ? cur.filter((x) => x !== attr.key) : [...cur, attr.key];
                                updateSimPatch({ allowed_attributes: next });
                              }}
                              className={`px-3 py-1.5 rounded-xl text-xs font-semibold border cursor-pointer ${
                                active ? "bg-indigo-600 text-white border-indigo-600" : "bg-white text-slate-600 border-slate-300"
                              }`}
                            >
                              {active ? "✓ " : ""}{attr.label}
                            </button>
                          );
                        })}
                      </div>
                    </Card>
                  )}

                  {/* Onboarding / 1-click consent activation */}
                  {simSettings && (!simSettings.consent_granted || !simSettings.ethics_protocol_signed || simSettings.paused) ? (
                    <Card className="p-6 border-indigo-200 bg-indigo-50/40 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                      <div className="space-y-1.5 max-w-2xl">
                        <h4 className="font-bold text-base text-slate-900">
                          {tr("Entraînement pratique anti-phishing (100 % sans risque)", "Hands-on Anti-Phishing Training (100% safe)")}
                        </h4>
                        <p className="text-xs text-slate-700 leading-relaxed">
                          {tr(
                            "Recevez des messages simulés réalistes (marques fictives), décidez de les signaler ou d'inspecter le lien, puis découvrez instantanément les indices pièges. Zéro donnée collectée.",
                            "Receive realistic simulated messages (fictional brands), decide whether to report or inspect, and get instant clue breakdowns. Zero data collected."
                          )}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={activateTraining}
                        className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-sm shrink-0 cursor-pointer"
                      >
                        {tr("Activer l'entraînement (Je consens)", "Enable training (I consent)")}
                      </button>
                    </Card>
                  ) : (
                    <>
                      {/* 8 Diverse Scenario Cards */}
                      <div className="space-y-2.5">
                        <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
                          {tr("1. Choisissez un scénario à tester (8 cas pratiques)", "1. Pick a scenario to practice (8 real-world cases)")}
                        </div>
                        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
                          {[
                            {
                              key: "urgent_delivery",
                              title: tr("Colis bloqué en douane", "Urgent customs parcel"),
                              sub: "ColisExpress Maghreb",
                              hint: tr("SMS/Mail • Frais de 4,50 TND", "SMS/Email • 4.50 TND fee"),
                            },
                            {
                              key: "bank_mfa_reset",
                              title: tr("Alerte sécurité bancaire", "Bank security alert"),
                              sub: "Banque Azur Méditerranée",
                              hint: tr("MFA • Vol de code OTP", "MFA • OTP theft pretext"),
                            },
                            {
                              key: "hr_policy_update",
                              title: tr("Règlement RH urgent", "Urgent HR policy"),
                              sub: "CloudDocs Atlas",
                              hint: tr("Interne • Signature avant ce soir", "Workplace • Sign tonight"),
                            },
                            {
                              key: "campus_scholarship",
                              title: tr("Dossier bourse étudiant", "Campus scholarship"),
                              sub: "Portail Campus Horizon",
                              hint: tr("Étudiant • Ciblage établissement", "Student • Campus pretext"),
                            },
                            {
                              key: "tax_refund_scam",
                              title: tr("Remboursement fiscal / CNSS", "Tax / CNSS refund"),
                              sub: "Portail e-Fiscalité & CNSS",
                              hint: tr("Administration • RIB réclamé sous 48h", "Gov • Bank IBAN within 48h"),
                            },
                            {
                              key: "social_copyright_strike",
                              title: tr("Suspension réseau social", "Social media suspension"),
                              sub: "Support Sécurité Réseaux",
                              hint: tr("Réseaux • Faux appel droits d'auteur", "Social • Fake copyright appeal"),
                            },
                            {
                              key: "cloud_storage_full",
                              title: tr("Messagerie & Cloud saturés", "Cloud mailbox full"),
                              sub: "Messagerie Cloud Pro",
                              hint: tr("Cloud • Quota à 99 %, perte d'e-mails", "Cloud • 99% quota warning"),
                            },
                            {
                              key: "ceo_giftcard_fraud",
                              title: tr("Fraude au président (VIP)", "CEO / Executive urgency"),
                              sub: "Direction Interne",
                              hint: tr("BEC • Demande confidentielle urgente", "BEC • Urgent confidential transfer"),
                            },
                          ].map((sc) => (
                            <button
                              key={sc.key}
                              type="button"
                              disabled={launchingSim}
                              onClick={() => launchScenario(sc.key)}
                              className="text-start p-4 rounded-2xl border border-slate-200 bg-white hover:border-indigo-400 hover:shadow-sm transition-all space-y-1 cursor-pointer disabled:opacity-50"
                            >
                              <div className="font-bold text-xs text-slate-900">{sc.title}</div>
                              <div className="text-[11px] font-medium text-indigo-600">{sc.sub}</div>
                              <div className="text-[11px] text-slate-500">{sc.hint}</div>
                            </button>
                          ))}
                        </div>
                      </div>

                      {/* 2. Active Exercise & Instant Educational Debrief */}
                      {activeSim && (
                        <Card className="p-6 space-y-4">
                          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                            <div className="space-y-0.5">
                              <div className="text-[11px] font-semibold text-slate-500 uppercase">
                                {tr("2. Analysez ce message reçu", "2. Inspect this received message")}
                              </div>
                              <h4 className="font-bold text-base text-slate-900">{activeSim.subject}</h4>
                              <div className="text-xs text-slate-500">
                                {tr("Expéditeur affiché :", "Displayed sender:")} <strong>{activeSim.fictional_brand}</strong>
                              </div>
                            </div>
                            <Badge variant={activeSim.status === "reported" ? "emerald" : activeSim.status === "clicked" || activeSim.status === "debriefed" ? "rose" : "amber"}>
                              {activeSim.status === "reported"
                                ? tr("Bien signalé ✓", "Reported ✓")
                                : activeSim.status === "clicked" || activeSim.status === "debriefed"
                                ? tr("Lien cliqué (piège)", "Link clicked (trap)")
                                : tr("En attente de votre action", "Awaiting your decision")}
                            </Badge>
                          </div>

                          <pre className="text-xs sm:text-sm whitespace-pre-wrap bg-slate-50 p-4 rounded-xl border border-slate-200 font-sans text-slate-800 leading-relaxed">
                            {activeSim.body_text.replace("[PRIVACYGUARD-SIMULATION]\n", "").replace("[PRIVACYGUARD-SIMULATION]", "").trim()}
                          </pre>

                          {activeSim.status === "delivered" || activeSim.status === "opened" ? (
                            <div className="flex flex-wrap items-center gap-3 pt-1">
                              <button
                                type="button"
                                onClick={() => recordSimDecision(activeSim.id, "reported")}
                                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold cursor-pointer shadow-sm"
                              >
                                <Flag className="w-4 h-4" /> {tr("Signaler comme phishing (Bon réflexe)", "Report as phishing (Safe)")}
                              </button>
                              <button
                                type="button"
                                onClick={() => recordSimDecision(activeSim.id, "clicked")}
                                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-950 text-xs font-semibold cursor-pointer"
                              >
                                {tr("Cliquer sur le lien du message", "Click message link")} <ExternalLink className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          ) : (
                            <div
                              className={`p-4 rounded-2xl border space-y-3 ${
                                activeSim.status === "reported"
                                  ? "bg-emerald-50 border-emerald-200"
                                  : "bg-amber-50 border-amber-200"
                              }`}
                            >
                              <div className="flex items-center gap-2 font-bold text-sm text-slate-900">
                                {activeSim.status === "reported" ? (
                                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                                ) : (
                                  <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0" />
                                )}
                                {activeSim.status === "reported"
                                  ? tr("Bravo ! Vous avez repéré la tentative de phishing.", "Well done! You spotted the phishing attempt.")
                                  : tr("Attention : vous avez cliqué sur un lien piégé. Voici les indices à retenir :", "Careful: you clicked a phishing link. Key clues to watch for:")}
                              </div>

                              <ul className="space-y-1 text-xs text-slate-800">
                                {activeSim.clues.map((clue, idx) => (
                                  <li key={idx}>• {clue}</li>
                                ))}
                              </ul>

                              <div className="pt-1 flex flex-wrap gap-3">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setTab("courses");
                                    setSelectedModule("simulation");
                                    setActiveLessonId(activeSim.status === "reported" ? "lesson-phishing-01" : "lesson-phishing-03");
                                  }}
                                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 hover:underline cursor-pointer"
                                >
                                  {activeSim.status === "reported"
                                    ? tr("Approfondir avec le cours Phishing", "Review Phishing lesson")
                                    : tr("Voir les réflexes d'urgence après un clic", "Learn emergency steps after a click")}{" "}
                                  <ArrowRight className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </div>
                          )}

                          {simInbox.length > 1 && (
                            <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center gap-2 text-xs">
                              <span className="font-semibold text-slate-500">{tr("Récents :", "Recent:")}</span>
                              {simInbox.slice(0, 5).map((item) => (
                                <button
                                  key={item.id}
                                  type="button"
                                  onClick={() => setActiveSimId(item.id)}
                                  className={`px-2.5 py-1 rounded-lg border cursor-pointer ${
                                    item.id === activeSim.id
                                      ? "bg-slate-900 text-white border-slate-900"
                                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                                  }`}
                                >
                                  {item.fictional_brand}
                                </button>
                              ))}
                            </div>
                          )}
                        </Card>
                      )}
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* TAB 2: HYBRID RAG AI TUTOR ASSISTANT */}
      {tab === "assistant" && (
        <Card className="p-6 space-y-5 max-w-4xl">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-indigo-600" />
                {tr("Assistant Tuteur Vie Privée", "Privacy Tutor Assistant")}
              </h3>
            </div>
            {ragHistory.length > 0 && (
              <button
                type="button"
                onClick={() => setRagHistory([])}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800 cursor-pointer"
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
                className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-xs font-medium text-slate-700 transition-colors cursor-pointer text-start disabled:opacity-50"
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
                      <div className="bg-slate-900 text-white text-xs sm:text-sm px-4 py-2.5 rounded-2xl rounded-ee-sm max-w-[85%]">
                        {item.question}
                      </div>
                    </div>

                    <div
                      className={`p-4 rounded-2xl rounded-ss-sm border text-sm space-y-3 ${
                        ans.out_of_scope ? "bg-amber-50 border-amber-200" : "bg-indigo-50/70 border-indigo-200"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <Badge variant={ans.out_of_scope ? "amber" : isOllama ? "emerald" : "indigo"}>
                          {ans.out_of_scope
                            ? tr("Hors périmètre", "Out of scope")
                            : isOllama
                            ? "RAG Ollama"
                            : tr("RAG Vectoriel Local", "Local Vector RAG")}
                        </Badge>
                        {typeof ans.confidence === "number" && !ans.out_of_scope && (
                          <span className="font-semibold text-slate-500">
                            {tr("Pertinence", "Confidence")} : {Math.round(ans.confidence * 100)}%
                          </span>
                        )}
                      </div>

                      <p className="whitespace-pre-wrap text-slate-800 leading-relaxed text-xs sm:text-sm">{ans.answer}</p>

                      {ans.citations.length > 0 && (
                        <div className="pt-2 border-t border-indigo-200/80 space-y-1.5">
                          <div className="text-[11px] font-semibold text-slate-600">
                            {tr("Sources & cours associés :", "Sources & linked courses:")}
                          </div>
                          <div className="flex flex-wrap gap-2 text-xs">
                            {ans.citations.map((c) => (
                              <div
                                key={c.title}
                                className="inline-flex flex-wrap items-center gap-2 px-2.5 py-1.5 rounded-xl bg-white border border-indigo-200"
                              >
                                <span className="font-semibold text-slate-800">{c.title}</span>
                                {c.lesson_id && (
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setTab("courses");
                                      setSelectedModule("all");
                                      setActiveLessonId(c.lesson_id!);
                                    }}
                                    className="text-indigo-600 hover:underline font-semibold cursor-pointer"
                                  >
                                    {tr("Ouvrir la leçon", "Open lesson")}
                                  </button>
                                )}
                                <a
                                  href={c.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 text-slate-500 hover:text-indigo-700 hover:underline"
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

          <form onSubmit={askTutor} className="flex flex-col sm:flex-row gap-2 pt-2 border-t border-slate-100">
            <input
              type="text"
              required
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={tr("Posez votre question ici...", "Type your question here...")}
              className="flex-1 px-4 py-2.5 rounded-xl border border-slate-300 text-sm"
            />
            <button
              type="submit"
              disabled={asking}
              className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-sm font-semibold cursor-pointer"
            >
              {asking ? tr("Analyse RAG...", "Searching...") : tr("Demander", "Ask")}
            </button>
          </form>
        </Card>
      )}

      {/* TAB 3: CLEAN & SIMPLE PROGRESS DASHBOARD */}
      {tab === "progress" && data && (
        <div className="space-y-5">
          {/* 3 Clean Summary KPI Cards */}
          <div className="grid md:grid-cols-3 gap-4">
            <Card className="p-5 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {tr("Avancement global", "Overall progress")}
              </div>
              <div className="flex items-baseline justify-between">
                <span className="text-3xl font-extrabold text-slate-900">{progressPct}%</span>
                <span className="text-xs font-medium text-slate-500">
                  {data.completed_count} / {data.total_lessons} {tr("leçons", "lessons")}
                </span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                <div className="h-full bg-indigo-600 rounded-full transition-all" style={{ width: `${progressPct}%` }} />
              </div>
            </Card>

            <Card className="p-5 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {tr("Certificat de maîtrise", "Mastery certificate")}
              </div>
              {data.certificate_eligible ? (
                <div className="flex items-center gap-2 text-emerald-700 font-bold text-sm pt-1">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                  {tr("Certificat débloqué !", "Certificate unlocked!")}
                </div>
              ) : (
                <>
                  <div className="text-sm font-bold text-slate-900">
                    {tr(
                      `Encore ${Math.max(0, 5 - data.completed_count)} quiz validé(s)`,
                      `${Math.max(0, 5 - data.completed_count)} more quiz(zes) needed`
                    )}
                  </div>
                  <p className="text-xs text-slate-500">
                    {tr("Validez 5 leçons au total pour obtenir votre certificat.", "Complete 5 lessons overall to unlock your certificate.")}
                  </p>
                </>
              )}
            </Card>

            {nextLesson && (
              <Card className="p-5 border-indigo-200 bg-indigo-50/40 flex flex-col justify-between gap-3">
                <div className="space-y-1">
                  <div className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                    {tr("Prochaine leçon conseillée", "Recommended next")}
                  </div>
                  <div className="text-sm font-bold text-slate-900 line-clamp-2">{nextLesson.title}</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setTab("courses");
                    setSelectedModule("all");
                    setActiveLessonId(nextLesson.id);
                  }}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 hover:text-indigo-900 cursor-pointer w-fit"
                >
                  {tr("Reprendre ici", "Continue here")} <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </Card>
            )}
          </div>

          {/* Progression par module + Badges */}
          <div className="grid lg:grid-cols-3 gap-4">
            <Card className="lg:col-span-2 p-5 space-y-4">
              <h3 className="font-bold text-sm text-slate-900">
                {tr("Progression par module", "Progress by module")}
              </h3>
              <div className="space-y-3">
                {(data.modules || []).map((m) => {
                  const modLessons = data.lessons.filter((l) => l.module_key === m.key);
                  const modDone = modLessons.filter((l) => completedSet.has(l.id)).length;
                  const pct = modLessons.length > 0 ? Math.round((modDone / modLessons.length) * 100) : 0;
                  return (
                    <div key={m.key} className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-800">{m.label}</span>
                        <div className="flex items-center gap-3">
                          <span className="text-slate-500">
                            {modDone}/{modLessons.length}
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedModule(m.key);
                              setActiveLessonId(null);
                              setTab("courses");
                            }}
                            className="text-indigo-600 hover:underline font-semibold cursor-pointer"
                          >
                            {tr("Voir", "Open")} →
                          </button>
                        </div>
                      </div>
                      <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${pct === 100 ? "bg-emerald-500" : "bg-indigo-600"}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>

            <Card className="p-5 space-y-3">
              <h3 className="font-bold text-sm text-slate-900 flex items-center gap-2">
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
                  <p className="text-xs text-slate-500 leading-relaxed">
                    {tr(
                      "Réussissez un premier quiz dans « Cours par module » pour débloquer vos badges.",
                      "Pass your first quiz in 'Module Courses' to start earning badges."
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
