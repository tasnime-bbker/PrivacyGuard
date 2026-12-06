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
  const [quizFeedback, setQuizFeedback] = useState<Record<string, { passed: boolean; score: number; nextDays: number }>>({});

  const [question, setQuestion] = useState("");
  const [ragHistory, setRagHistory] = useState<RagMessage[]>([]);
  const [asking, setAsking] = useState(false);

  const [showDpiaTable, setShowDpiaTable] = useState(false);

  const loadCatalogue = async () => {
    try {
      const [cat, comp] = await Promise.all([
        apiFetch<TutorCatalogue>("/api/v1/tutor/catalogue"),
        apiFetch<LegalTrainingData>("/api/v1/compliance/overview"),
      ]);
      setData(cat);
      setLegalTraining(comp);
    } catch {
      // unauthenticated
    }
  };

  useEffect(() => {
    loadCatalogue();
    if (typeof window !== "undefined") {
      if (window.location.hash === "#legal-training" || window.location.search.includes("tab=legal")) {
        setTab("courses");
        setSelectedModule("legal");
        setShowDpiaTable(true);
      }
    }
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

  const submitQuiz = async (lessonId: string, answerIdx: number) => {
    try {
      const res = await apiFetch<{ score: number; passed: boolean; next_review_in_days: number }>(
        "/api/v1/tutor/quiz/submit",
        {
          method: "POST",
          body: JSON.stringify({ lesson_id: lessonId, answers: [answerIdx] }),
        }
      );
      setQuizFeedback((prev) => ({
        ...prev,
        [lessonId]: { passed: res.passed, score: res.score, nextDays: res.next_review_in_days },
      }));
      pushToast(
        tr(
          `Quiz : ${res.score}% (${res.passed ? "Validé" : "À revoir"}) — Prochaine révision dans ${res.next_review_in_days} j`,
          `Quiz: ${res.score}% (${res.passed ? "Passed" : "Needs review"}) — Next review in ${res.next_review_in_days}d`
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
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <GraduationCap className="w-7 h-7 text-indigo-600" />
            {tr("Tuteur Vie Privée & Droits Numériques", "Privacy Tutor & Digital Rights")}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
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

              {activeLesson.quiz.length > 0 && (
                <div className="rounded-2xl bg-slate-50 border border-slate-200 p-5 space-y-3 max-w-3xl">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
                    {tr("Vérifiez votre compréhension", "Check your understanding")}
                  </div>
                  <div className="text-sm font-bold text-slate-900">{activeLesson.quiz[0].question}</div>
                  <div className="space-y-2">
                    {activeLesson.quiz[0].options.map((opt, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => submitQuiz(activeLesson.id, idx)}
                        className="block w-full text-start px-4 py-2.5 rounded-xl bg-white border border-slate-200 hover:border-indigo-500 hover:bg-indigo-50/40 text-xs font-medium text-slate-800 transition-colors cursor-pointer"
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                  {quizFeedback[activeLesson.id] && (
                    <div
                      className={`text-xs font-semibold px-3 py-2 rounded-xl ${
                        quizFeedback[activeLesson.id].passed
                          ? "bg-emerald-100 text-emerald-900"
                          : "bg-amber-100 text-amber-900"
                      }`}
                    >
                      {quizFeedback[activeLesson.id].passed
                        ? tr(
                            `Bravo ! Score ${quizFeedback[activeLesson.id].score}% — Révision planifiée dans ${quizFeedback[activeLesson.id].nextDays} j.`,
                            `Great! Score ${quizFeedback[activeLesson.id].score}% — Next review in ${quizFeedback[activeLesson.id].nextDays}d.`
                          )
                        : tr(
                            "Pas tout à fait, relisez les points clés et réessayez.",
                            "Not quite — review the key takeaways and try again."
                          )}
                    </div>
                  )}
                </div>
              )}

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
                  {activeLesson.module_href && (
                    <Link
                      href={activeLesson.module_href}
                      className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:underline"
                    >
                      {tr("Pratiquer dans le module", "Practice in module")} <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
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
                {tr("Agent RAG Tuteur — Assistant Sourcé", "RAG Tutor Agent — Grounded Assistant")}
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                {tr(
                  "Recherche vectorielle TF-IDF sur nos 24 cours vérifiés (+ synthèse Ollama si actif), avec citations obligatoires et refus hors périmètre.",
                  "TF-IDF vector retrieval across 24 verified lessons (+ Ollama synthesis when active), with mandatory citations and out-of-scope guardrails."
                )}
              </p>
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
