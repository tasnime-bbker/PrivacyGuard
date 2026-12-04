"use client";

import React, { useEffect, useState } from "react";
import {
  GraduationCap,
  MessageSquare,
  BookOpen,
  Award,
  CheckCircle2,
  ExternalLink,
  ShieldCheck,
} from "lucide-react";
import { apiFetch, TutorCatalogue } from "@/lib/api-client";
import { Badge, Card, useToast } from "@/components/ui";

interface RagAnswer {
  grounded: boolean;
  out_of_scope: boolean;
  answer: string;
  citations: Array<{ title: string; source_name: string; source_url: string; validated_at: string }>;
}

export default function TutorPage() {
  const { pushToast } = useToast();
  const [data, setData] = useState<TutorCatalogue | null>(null);
  const [selectedTheme, setSelectedTheme] = useState<string>("all");
  const [question, setQuestion] = useState("");
  const [ragAnswer, setRagAnswer] = useState<RagAnswer | null>(null);
  const [showPlacement, setShowPlacement] = useState(false);
  const [placementScores, setPlacementScores] = useState<Record<string, number>>({});
  const [charterText, setCharterText] = useState<string[]>([
    "Utiliser un mot de passe unique par service + TOTP / Passkey",
    "Ne jamais fournir de données excessives dans les formulaires",
    "Vérifier l'expéditeur officiel avant tout clic sur un lien urgent",
  ]);

  const loadCatalogue = async () => {
    try {
      const cat = await apiFetch<TutorCatalogue>("/api/v1/tutor/catalogue");
      setData(cat);
    } catch {
      // unauthenticated
    }
  };

  useEffect(() => {
    loadCatalogue();
  }, []);

  const askTutor = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiFetch<RagAnswer>("/api/v1/tutor/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    });
    setRagAnswer(res);
  };

  const submitQuiz = async (lessonId: string, answerIdx: number) => {
    const res = await apiFetch<{ score: number; passed: boolean; next_review_in_days: number }>(
      "/api/v1/tutor/quiz/submit",
      {
        method: "POST",
        body: JSON.stringify({ lesson_id: lessonId, answers: [answerIdx] }),
      }
    );
    pushToast(
      `Quiz : ${res.score}% (${res.passed ? "Validé" : "À revoir"}) — Prochaine révision dans ${res.next_review_in_days} j`,
      res.passed ? "success" : "info"
    );
    await loadCatalogue();
  };

  const submitPlacement = async () => {
    const res = await apiFetch<{ recommended_themes: string[] }>("/api/v1/tutor/placement", {
      method: "POST",
      body: JSON.stringify({ answers: placementScores }),
    });
    setShowPlacement(false);
    pushToast(`Profil calculé ! Thèmes prioritaires : ${res.recommended_themes.join(", ") || "Tous maîtrisés"}`, "success");
    await loadCatalogue();
  };

  const signCharter = async () => {
    await apiFetch("/api/v1/tutor/charter", {
      method: "POST",
      body: JSON.stringify({ commitments: charterText, signed: true }),
    });
    pushToast("Charte personnelle de sécurité enregistrée (FR-T10)", "success");
    await loadCatalogue();
  };

  const filteredLessons =
    data?.lessons.filter((l) => selectedTheme === "all" || l.theme === selectedTheme) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <GraduationCap className="w-7 h-7 text-indigo-600" />
            C5 — Tuteur Vie Privée, Parcours Adaptatif & RAG
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            21 micro-leçons sourcées sur 7 thèmes, test de positionnement, répétition espacée et assistant RAG cité (FR-T06).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowPlacement(!showPlacement)}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
          >
            Test de positionnement (7 thèmes)
          </button>
          {data && (
            <Badge variant={data.certificate_eligible ? "emerald" : "indigo"}>
              <Award className="w-3.5 h-3.5" /> {data.completed_count}/{data.total_lessons} validées
            </Badge>
          )}
        </div>
      </div>

      {/* Placement Test Interactive Panel */}
      {showPlacement && data && (
        <Card className="p-6 bg-indigo-50/60 border-indigo-200 space-y-4">
          <h3 className="font-bold text-slate-900">Évaluation initiale sur les 7 thèmes (FR-T01)</h3>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {data.themes.map((t) => (
              <div key={t.id} className="p-3 rounded-xl bg-white border border-slate-200 space-y-1.5">
                <div className="text-xs font-semibold text-slate-900">{t.label}</div>
                <select
                  value={placementScores[t.id] ?? 1}
                  onChange={(e) => setPlacementScores((p) => ({ ...p, [t.id]: Number(e.target.value) }))}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
                >
                  <option value={0}>Débutant (à renforcer)</option>
                  <option value={1}>Intermédiaire</option>
                  <option value={2}>Avancé</option>
                </select>
              </div>
            ))}
          </div>
          <button
            onClick={submitPlacement}
            className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold"
          >
            Calculer mon parcours adaptatif
          </button>
        </Card>
      )}

      {/* Skill Bars & Badges */}
      {data && (
        <div className="grid lg:grid-cols-3 gap-4">
          <Card className="lg:col-span-2 p-5 space-y-3">
            <h3 className="font-bold text-sm text-slate-900">Profil de compétences & Répétition espacée</h3>
            <div className="grid sm:grid-cols-2 gap-3">
              {data.themes.map((t) => {
                const prog = data.progress[t.id];
                const score = prog?.skill_score ?? 0;
                return (
                  <div key={t.id} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-medium text-slate-700">{t.label}</span>
                      <span className="font-bold text-indigo-600">{score}%</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                      <div className="h-full bg-indigo-600 rounded-full transition-all" style={{ width: `${score}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>

          <Card className="p-5 space-y-3">
            <h3 className="font-bold text-sm text-slate-900 flex items-center gap-2">
              <Award className="w-4 h-4 text-amber-500" /> Badges & Certificat (FR-T09)
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {data.badges.length > 0 ? (
                data.badges.map((b) => <Badge key={b} variant="amber">{b}</Badge>)
              ) : (
                <span className="text-xs text-slate-500">Complétez un quiz pour débloquer votre premier badge.</span>
              )}
            </div>
            {data.certificate_eligible && (
              <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 font-semibold flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                Certificat de maîtrise PrivacyGuard débloqué !
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Grounded RAG Assistant */}
      <Card className="p-6 space-y-3">
        <h3 className="font-bold text-lg text-slate-900 flex items-center gap-2">
          <MessageSquare className="w-5 h-5 text-indigo-600" />
          Assistant Tuteur RAG Sourcé (FR-T06)
        </h3>
        <form onSubmit={askTutor} className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            required
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ex: Quelle est la différence entre Passkey et SMS, ou comment saisir l'INPDP ?"
            className="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
          />
          <button
            type="submit"
            className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
          >
            Poser la question
          </button>
        </form>
        {ragAnswer && (
          <div
            className={`p-4 rounded-xl border text-sm space-y-2 ${
              ragAnswer.out_of_scope ? "bg-amber-50 border-amber-200" : "bg-indigo-50/70 border-indigo-200"
            }`}
          >
            <p className="whitespace-pre-wrap text-slate-800">{ragAnswer.answer}</p>
            {ragAnswer.citations.length > 0 && (
              <div className="pt-2 border-t border-indigo-200 flex flex-wrap gap-2 text-xs">
                {ragAnswer.citations.map((c) => (
                  <a
                    key={c.title}
                    href={c.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-indigo-200 text-indigo-700 hover:underline"
                  >
                    {c.title} ({c.source_name}) <ExternalLink className="w-3 h-3" />
                  </a>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      {/* Filter Pills */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setSelectedTheme("all")}
          className={`px-3 py-1.5 rounded-xl text-xs font-semibold ${
            selectedTheme === "all" ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-700"
          }`}
        >
          Tous les thèmes ({data?.lessons.length ?? 0})
        </button>
        {data?.themes.map((t) => (
          <button
            key={t.id}
            onClick={() => setSelectedTheme(t.id)}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold ${
              selectedTheme === t.id ? "bg-indigo-600 text-white" : "bg-white border border-slate-200 text-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Lesson Grid */}
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filteredLessons.map((l) => (
          <Card key={l.id} className="p-5 flex flex-col justify-between space-y-3">
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[11px]">
                <Badge variant="indigo">{l.level}</Badge>
                <span className="text-slate-500">{l.duration_minutes} min • validé {l.validated_at}</span>
              </div>
              <h4 className="font-bold text-sm text-slate-900 flex items-start gap-2">
                <BookOpen className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                <span>{l.title}</span>
              </h4>
              <p className="text-xs text-slate-600 leading-relaxed">{l.content_md}</p>
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-100">
              <a
                href={l.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 hover:underline"
              >
                Source : {l.source_name} <ExternalLink className="w-3 h-3" />
              </a>

              {l.quiz.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <div className="text-xs font-semibold text-slate-800">{l.quiz[0].question}</div>
                  {l.quiz[0].options.map((opt, idx) => (
                    <button
                      key={idx}
                      onClick={() => submitQuiz(l.id, idx)}
                      className="block w-full text-start px-3 py-1.5 rounded-lg border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/50 text-xs transition-colors"
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </Card>
        ))}
      </div>

      {/* Personal Security Charter (FR-T10) */}
      <Card className="p-6 space-y-3">
        <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-emerald-600" />
          Ma Charte Personnelle de Sécurité (FR-T10)
        </h3>
        <div className="space-y-2">
          {charterText.map((c, idx) => (
            <input
              key={idx}
              type="text"
              value={c}
              onChange={(e) => {
                const next = [...charterText];
                next[idx] = e.target.value;
                setCharterText(next);
              }}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs"
            />
          ))}
        </div>
        <button
          onClick={signCharter}
          className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
        >
          Signer ma charte personnelle
        </button>
      </Card>
    </div>
  );
}
