"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";
import { LessonPedagogy } from "@/components/LessonPedagogy";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  MessageSquare,
  BookOpen,
  Award,
  CheckCircle2,
  ExternalLink,
  Scale,
  ArrowRight,
  ArrowLeft,
  FolderLock,
  ChevronDown,
  ChevronUp,
  MailWarning,
  Flag,
  Trash2,
  SlidersHorizontal,
  ShieldAlert,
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

type TutorTab = "courses" | "practice" | "assistant" | "progress";

function TutorPage() {
  const { locale, tr } = useI18n();
  const { pushToast } = useToast();
  const confirm = useConfirm();
  const [tab, setTab] = useState<TutorTab>("courses");
  const [data, setData] = useState<TutorCatalogue | null>(null);
  const [catalogueError, setCatalogueError] = useState(false);
  const [legalTraining, setLegalTraining] = useState<LegalTrainingData | null>(null);

  const [selectedModule, setSelectedModule] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [activeLessonId, setActiveLessonId] = useState<string | null>(null);
  const lessonHeading = useRef<HTMLHeadingElement>(null);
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

  // Phishing Training Lab state (inside fraud_inspector track)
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
    setCatalogueError(false);
    const [catalogue, compliance] = await Promise.allSettled([
      apiFetch<TutorCatalogue>(`/api/v1/tutor/catalogue?lang=${encodeURIComponent(lang)}`),
      apiFetch<LegalTrainingData>("/api/v1/compliance/overview"),
    ]);
    if (catalogue.status === "fulfilled") setData(catalogue.value);
    else setCatalogueError(true);
    if (compliance.status === "fulfilled") setLegalTraining(compliance.value);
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
        setTab("practice");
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
    const ok = await confirm({
      title: tr("Réinitialiser l'entraînement", "Reset Training Lab"),
      message: tr("Supprimer tout l'historique d'exercices phishing et mettre en pause ?", "Delete your phishing drill history and pause training?"),
      confirmLabel: tr("Tout supprimer", "Delete all"),
      tone: "danger",
    });
    if (!ok) return;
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
    tr("Quels signaux rouges trahissent un formulaire piégé ?", "Which red flags reveal a dangerous web form?"),
    tr("Quelle est la différence entre Passkey et SMS pour la MFA ?", "What is the difference between Passkey and SMS for MFA?"),
  ];

  const views = [
    { id: "courses", label: tr("Leçons", "Lessons"), icon: BookOpen },
    { id: "practice", label: tr("Exercices de phishing", "Phishing practice"), icon: MailWarning },
    { id: "assistant", label: tr("Poser une question", "Ask a question"), icon: MessageSquare },
    { id: "progress", label: tr("Ma progression", "My progress"), icon: Award },
  ] as const;
  const renderedLessonId = tab === "courses" ? activeLesson?.id : undefined;

  useEffect(() => {
    if (renderedLessonId) lessonHeading.current?.focus();
  }, [renderedLessonId]);

  return (
    <div className="training">
      {tab === "courses" && !activeLesson && (
        <header className="pg-page-heading training-heading">
          <div>
            <h1>{tr("Apprendre et s’entraîner", "Learn and practise")}</h1>
            <p>{tr("Des leçons et des exercices pour protéger vos données.", "Lessons and exercises to help you protect your data.")}</p>
          </div>
          {data && (
            <div className="training-progress">
              <label htmlFor="tutor-progress">{data.completed_count}/{data.total_lessons} {tr("leçons validées", "lessons completed")}</label>
              <progress id="tutor-progress" max={100} value={progressPct} />
            </div>
          )}
        </header>
      )}

      <div className="training-navigation" role="group" aria-label={tr("Navigation de l’entraînement", "Training navigation")}>
        {views.map(({ id, label, icon: Icon }) => (
          <button key={id} type="button" aria-pressed={tab === id} onClick={() => setTab(id)}>
            <Icon size={17} aria-hidden="true" />{label}
          </button>
        ))}
      </div>

      {/* TAB 1: SECTION-ALIGNED TRACKS & RICH PEDAGOGICAL READER */}
      {tab === "courses" && (
        <div className="training-library">
          {activeLesson ? (
            <Card className="p-5 sm:p-8 space-y-6">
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
                  <h1 ref={lessonHeading} tabIndex={-1} className="training-reader-title">{activeLesson.title}</h1>
                  <p className="text-sm text-slate-600 dark:text-slate-300 font-medium">{activeLesson.summary}</p>
                  <div className="p-4 rounded-2xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-sm text-slate-800 dark:text-slate-200 leading-relaxed whitespace-pre-line">
                    {activeLesson.content_md}
                  </div>
                </div>

                {/* Step 2: Visual Diagram + Do/Don't + Comparison Table */}
                <div className="space-y-2.5">
                  <div className="text-[11px] font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
                    {tr("Guide visuel", "Visual guide")}
                  </div>
                  <LessonPedagogy lessonId={activeLesson.id} locale={locale} />
                </div>

                {/* Step 3: Key Takeaways */}
                {activeLesson.key_points && activeLesson.key_points.length > 0 && (
                  <div className="rounded-2xl bg-teal-50/70 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-800 p-4 space-y-2">
                    <div className="text-xs font-extrabold uppercase tracking-wide text-[#0f766e] dark:text-teal-300">
                      {tr("À retenir", "Key takeaways")}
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
              {nextLesson && selectedModule === "all" && !searchQuery.trim() && (
                <button type="button" className="training-spotlight" onClick={() => setActiveLessonId(nextLesson.id)}>
                  <span>
                    <span className="training-spotlight-label">{tr("Prochaine leçon", "Next lesson")}</span>
                    <span className="training-spotlight-title">{nextLesson.title}</span>
                  </span>
                  <span className="training-spotlight-time">{nextLesson.duration_minutes} min <ArrowRight size={17} aria-hidden="true" /></span>
                </button>
              )}
              <div className="training-filters">
                <label>{tr("Parcours", "Track")}
                  <select className="pg-input" value={selectedModule} onChange={(event) => setSelectedModule(event.target.value)}>
                    <option value="all">{tr("Tous les parcours", "All tracks")}</option>
                    {data?.modules?.map(({ key, label }) => <option key={key} value={key}>{label}</option>)}
                  </select>
                </label>
                <label>{tr("Rechercher une leçon", "Find a lesson")}
                  <input className="pg-input" type="search" value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder={tr("Titre ou sujet", "Title or topic")} />
                </label>
              </div>
              {selectedModule === "fraud_inspector" && (
                <button type="button" onClick={() => setTab("practice")} className="pg-text-link">
                  {tr("Ouvrir les exercices de phishing", "Open phishing practice")}<ArrowRight size={16} aria-hidden="true" />
                </button>
              )}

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

              {catalogueError && (
                <div role="alert">
                  <p>{tr("Impossible de charger les leçons.", "Could not load the lessons.")}</p>
                  <button type="button" className="pg-text-link" onClick={() => void loadCatalogue()}>{tr("Réessayer", "Try again")}</button>
                </div>
              )}
              {!data && !catalogueError && <p role="status">{tr("Chargement des leçons…", "Loading lessons…")}</p>}
              {data && (
                <section className="training-index" aria-labelledby="lesson-catalogue-title">
                  <h2 id="lesson-catalogue-title">{tr("Catalogue des leçons", "Lesson catalogue")}</h2>
                  {filteredLessons.length ? (
                    <ul>
                      {filteredLessons.map((lesson) => (
                        <li key={lesson.id}>
                          <button type="button" className="training-lesson" onClick={() => setActiveLessonId(lesson.id)}>
                            <span>
                              {lesson.module_label && <span className="training-lesson-module">{lesson.module_label}</span>}
                              <strong>{lesson.title}</strong>
                              <span className="training-lesson-summary">{lesson.summary}</span>
                            </span>
                            <span className="training-lesson-meta">
                              {completedSet.has(lesson.id) && <CheckCircle2 size={16} aria-label={tr("Validé", "Completed")} />}
                              {lesson.duration_minutes} min <ArrowRight size={17} aria-hidden="true" />
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="candidate-empty">{tr("Aucune leçon ne correspond à ces filtres.", "No lessons match these filters.")}</p>}
                </section>
              )}
            </>
          )}
        </div>
      )}

      {tab === "practice" && (
        <section className="training-simulation space-y-5" aria-labelledby="practice-title">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <h1 id="practice-title" className="training-view-title">{tr("Boîte de réception simulée", "Practice inbox")}</h1>
              <p>{tr("Choisissez une situation et décidez comment réagir.", "Choose a scenario and decide how to respond.")}</p>
            </div>

            {simSettings && (
              <button
                type="button"
                onClick={() => setShowSimPrivacy(!showSimPrivacy)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold cursor-pointer"
              >
                <SlidersHorizontal className="w-3.5 h-3.5" /> {tr("Confidentialité & Arrêt", "Privacy & Reset")}
              </button>
            )}
          </div>

          {simStats && simStats.total > 0 && (
            <dl className="training-stats">
              <div><dt>{tr("Exercices", "Drills")}</dt><dd>{simStats.total}</dd></div>
              <div><dt>{tr("Taux de détection", "Detection rate")}</dt><dd>{simStats.detection_rate}%</dd></div>
              <div><dt>{tr("Temps de réaction moyen", "Average response time")}</dt>
                <dd>{simStats.avg_reaction_seconds ? `${simStats.avg_reaction_seconds} s` : "—"}</dd></div>
            </dl>
          )}

          {showSimPrivacy && simSettings && (
            <Card className="p-5 space-y-4 bg-slate-50/70 dark:bg-slate-900/60">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-bold text-slate-900 dark:text-white">{tr("Contrôle de votre vie privée", "Your privacy controls")}</div>
                  <p className="text-xs text-slate-600 dark:text-slate-300">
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
                        active
                          ? "bg-[#0f766e] dark:bg-teal-500 text-white dark:text-slate-950 border-[#0f766e]"
                          : "bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-300 dark:border-slate-700"
                      }`}
                    >
                      {active ? "✓ " : ""}{attr.label}
                    </button>
                  );
                })}
              </div>
            </Card>
          )}

          {simSettings && (!simSettings.consent_granted || !simSettings.ethics_protocol_signed || simSettings.paused) ? (
            <Card className="p-6 border-teal-200 dark:border-teal-800 bg-teal-50/40 dark:bg-teal-950/30 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1.5 max-w-2xl">
                <h4 className="font-bold text-base text-slate-900 dark:text-white">
                  {tr("Entraînement pratique anti-phishing (100 % sans risque)", "Hands-on Anti-Phishing Training (100% safe)")}
                </h4>
                <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
                  {tr(
                    "Les messages sont fictifs. Vos choix et vos temps de réponse sont enregistrés pour suivre votre progression.",
                    "The messages are fictional. Your choices and response times are recorded so you can track your progress."
                  )}
                </p>
              </div>
              <button
                type="button"
                onClick={activateTraining}
                className="px-5 py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 text-white dark:text-slate-950 text-xs font-bold shadow-sm shrink-0 cursor-pointer"
              >
                {tr("Activer l'entraînement (Je consens)", "Enable training (I consent)")}
              </button>
            </Card>
          ) : (
            <>
              <div className="space-y-2.5">
                <div className="text-xs font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  {tr("Choisir un scénario", "Choose a scenario")}
                </div>
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {[
                    { key: "urgent_delivery", title: tr("Colis bloqué en douane", "Urgent customs parcel"), sub: "ColisExpress Maghreb", hint: tr("SMS/Mail • Frais de 4,50 TND", "SMS/Email • 4.50 TND fee") },
                    { key: "bank_mfa_reset", title: tr("Alerte sécurité bancaire", "Bank security alert"), sub: "Banque Azur Méditerranée", hint: tr("MFA • Vol de code OTP", "MFA • OTP theft pretext") },
                    { key: "hr_policy_update", title: tr("Règlement RH urgent", "Urgent HR policy"), sub: "CloudDocs Atlas", hint: tr("Interne • Signature ce soir", "Workplace • Sign tonight") },
                    { key: "campus_scholarship", title: tr("Dossier bourse étudiant", "Campus scholarship"), sub: "Portail Campus Horizon", hint: tr("Étudiant • Ciblage campus", "Student • Campus pretext") },
                    { key: "tax_refund_scam", title: tr("Remboursement fiscal / CNSS", "Tax / CNSS refund"), sub: "Portail e-Fiscalité & CNSS", hint: tr("Admin • RIB sous 48h", "Gov • IBAN within 48h") },
                    { key: "social_copyright_strike", title: tr("Suspension réseau social", "Social media suspension"), sub: "Support Sécurité Réseaux", hint: tr("Réseaux • Faux appel", "Social • Fake appeal") },
                    { key: "cloud_storage_full", title: tr("Messagerie & Cloud saturés", "Cloud mailbox full"), sub: "Messagerie Cloud Pro", hint: tr("Cloud • Quota à 99 %", "Cloud • 99% quota warning") },
                    { key: "ceo_giftcard_fraud", title: tr("Fraude au président (VIP)", "CEO / Executive urgency"), sub: "Direction Interne", hint: tr("BEC • Demande confidentielle", "BEC • Urgent transfer") },
                  ].map((sc) => (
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
                <Card className="p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
                    <div className="space-y-0.5">
                      <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase">
                        {tr("Message simulé", "Simulated message")}
                      </div>
                      <h4 className="font-bold text-base text-slate-900 dark:text-white">{activeSim.subject}</h4>
                      <div className="text-xs text-slate-500 dark:text-slate-400">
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

                  <pre className="text-xs sm:text-sm whitespace-pre-wrap bg-slate-50 dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-700 font-sans text-slate-800 dark:text-slate-200 leading-relaxed">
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
                          ? "bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800"
                          : "bg-amber-50 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800"
                      }`}
                    >
                      <div className="flex items-center gap-2 font-bold text-sm text-slate-900 dark:text-white">
                        {activeSim.status === "reported" ? (
                          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                        ) : (
                          <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0" />
                        )}
                        {activeSim.status === "reported"
                          ? tr("Bravo ! Vous avez repéré la tentative de phishing.", "Well done! You spotted the phishing attempt.")
                          : tr("Attention : vous avez cliqué sur un lien piégé. Voici les indices à retenir :", "Careful: you clicked a phishing link. Key clues to watch for:")}
                      </div>

                      <ul className="space-y-1 text-xs text-slate-800 dark:text-slate-200">
                        {activeSim.clues.map((clue, idx) => (
                          <li key={idx}>• {clue}</li>
                        ))}
                      </ul>

                      <div className="pt-1 flex flex-wrap gap-3">
                        <button
                          type="button"
                          onClick={() => {
                            setTab("courses");
                            setSelectedModule("fraud_inspector");
                            setActiveLessonId(activeSim.status === "reported" ? "lesson-phishing-01" : "lesson-phishing-03");
                          }}
                          className="inline-flex items-center gap-1 text-xs font-bold text-[#0f766e] dark:text-teal-400 hover:underline cursor-pointer"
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
                    <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-semibold text-slate-500 dark:text-slate-400">{tr("Récents :", "Recent:")}</span>
                      {simInbox.slice(0, 5).map((item) => (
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
            </>
          )}
        </section>
      )}

      {/* TAB 2: HYBRID RAG AI TUTOR ASSISTANT */}
      {tab === "assistant" && (
        <Card className="p-6 space-y-5 max-w-4xl">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="training-view-title">{tr("Assistant vie privée", "Privacy tutor")}</h1>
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
          <h1 className="training-view-title">{tr("Ma progression", "My progress")}</h1>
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
