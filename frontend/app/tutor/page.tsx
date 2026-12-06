"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  GraduationCap,
  MessageSquare,
  BookOpen,
  Award,
  CheckCircle2,
  ExternalLink,
  ShieldCheck,
  Scale,
  ArrowRight,
  Clock,
  FolderLock,
  FileText,
} from "lucide-react";
import { apiFetch, TutorCatalogue } from "@/lib/api-client";
import { Badge, Card, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

interface RagAnswer {
  grounded: boolean;
  out_of_scope: boolean;
  answer: string;
  citations: Array<{ title: string; source_name: string; source_url: string; validated_at: string }>;
}

interface LegalTrainingData {
  processing_register: Array<{ id: string; module: string; purpose: string; legal_basis: string; retention: string }>;
  legal_mapping: Array<{ framework: string; articles: string; status: string }>;
}

function TutorPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [data, setData] = useState<TutorCatalogue | null>(null);
  const [selectedTheme, setSelectedTheme] = useState<string>("all");
  const [selectedModule, setSelectedModule] = useState<string>("all");
  const [question, setQuestion] = useState("");
  const [ragAnswer, setRagAnswer] = useState<RagAnswer | null>(null);
  const [showPlacement, setShowPlacement] = useState(false);
  const [legalTraining, setLegalTraining] = useState<LegalTrainingData | null>(null);
  const [placementScores, setPlacementScores] = useState<Record<string, number>>({});
  const [charterText, setCharterText] = useState<string[]>([
    "Utiliser un mot de passe unique par service + TOTP / Passkey",
    "Ne jamais fournir de données excessives dans les formulaires",
    "Vérifier l'expéditeur officiel avant tout clic sur un lien urgent",
  ]);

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
      tr(
        `Quiz : ${res.score}% (${res.passed ? "Validé" : "À revoir"}) — Prochaine révision dans ${res.next_review_in_days} j`,
        `Quiz: ${res.score}% (${res.passed ? "Passed" : "Needs review"}) — Next review in ${res.next_review_in_days}d`
      ),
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
    pushToast(
      tr(
        `Profil calculé ! Thèmes prioritaires : ${res.recommended_themes.join(", ") || "Tous maîtrisés"}`,
        `Profile computed! Priority themes: ${res.recommended_themes.join(", ") || "All mastered"}`
      ),
      "success"
    );
    await loadCatalogue();
  };

  const signCharter = async () => {
    await apiFetch("/api/v1/tutor/charter", {
      method: "POST",
      body: JSON.stringify({ commitments: charterText, signed: true }),
    });
    pushToast(tr("Charte personnelle de sécurité enregistrée (FR-T10)", "Personal security charter saved (FR-T10)"), "success");
    await loadCatalogue();
  };

  const filteredLessons =
    data?.lessons.filter(
      (l) =>
        (selectedTheme === "all" || l.theme === selectedTheme) &&
        (selectedModule === "all" || l.module_key === selectedModule)
    ) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <GraduationCap className="w-7 h-7 text-indigo-600" />
            {tr("Tuteur Vie Privée, Cours par Module & Formation Légale", "Privacy Tutor, Per-Module Courses & Legal Training")}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            {tr(
              "Micro-leçons sourcées liées à chaque module de la plateforme, droits RGPD / Loi 2004-63, délai de 30 jours, cas de signalement et assistant RAG cité.",
              "Cited micro-lessons linked to every platform module, GDPR / Law 2004-63 rights, 30-day deadlines, reporting cases, and cited RAG assistant."
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowPlacement(!showPlacement)}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
          >
            {tr("Test de positionnement (7 thèmes)", "Placement test (7 themes)")}
          </button>
          {data && (
            <Badge variant={data.certificate_eligible ? "emerald" : "indigo"}>
              <Award className="w-3.5 h-3.5" /> {data.completed_count}/{data.total_lessons} {tr("validées", "completed")}
            </Badge>
          )}
        </div>
      </div>

      {showPlacement && data && (
        <Card className="p-6 bg-indigo-50/60 border-indigo-200 space-y-4">
          <h3 className="font-bold text-slate-900">{tr("Évaluation initiale sur les 7 thèmes (FR-T01)", "Initial 7-theme placement assessment (FR-T01)")}</h3>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {data.themes.map((t) => (
              <div key={t.id} className="p-3 rounded-xl bg-white border border-slate-200 space-y-1.5">
                <div className="text-xs font-semibold text-slate-900">{t.label}</div>
                <select
                  value={placementScores[t.id] ?? 1}
                  onChange={(e) => setPlacementScores((p) => ({ ...p, [t.id]: Number(e.target.value) }))}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
                >
                  <option value={0}>{tr("Débutant (à renforcer)", "Beginner (needs focus)")}</option>
                  <option value={1}>{tr("Intermédiaire", "Intermediate")}</option>
                  <option value={2}>{tr("Avancé", "Advanced")}</option>
                </select>
              </div>
            ))}
          </div>
          <button
            onClick={submitPlacement}
            className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold"
          >
            {tr("Calculer mon parcours adaptatif", "Compute adaptive path")}
          </button>
        </Card>
      )}

      {data && (
        <div className="grid lg:grid-cols-3 gap-4">
          <Card className="lg:col-span-2 p-5 space-y-3">
            <h3 className="font-bold text-sm text-slate-900">{tr("Profil de compétences & Répétition espacée", "Skill profile & Spaced repetition")}</h3>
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
              <Award className="w-4 h-4 text-amber-500" /> {tr("Badges & Certificat (FR-T09)", "Badges & Certificate (FR-T09)")}
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {data.badges.length > 0 ? (
                data.badges.map((b) => <Badge key={b} variant="amber">{b}</Badge>)
              ) : (
                <span className="text-xs text-slate-500">{tr("Complétez un quiz pour débloquer votre premier badge.", "Complete a quiz to unlock your first badge.")}</span>
              )}
            </div>
            {data.certificate_eligible && (
              <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 font-semibold flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                {tr("Certificat de maîtrise PrivacyGuard débloqué !", "PrivacyGuard mastery certificate unlocked!")}
              </div>
            )}
          </Card>
        </div>
      )}

      <Card className="p-6 space-y-3">
        <h3 className="font-bold text-lg text-slate-900 flex items-center gap-2">
          <MessageSquare className="w-5 h-5 text-indigo-600" />
          {tr("Assistant Tuteur RAG Sourcé (FR-T06)", "Grounded RAG Tutor Assistant (FR-T06)")}
        </h3>
        <form onSubmit={askTutor} className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            required
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={tr("Ex: Quelle est la différence entre Passkey et SMS, ou comment saisir l'INPDP ?", "E.g.: Difference between Passkeys and SMS, or how to file with INPDP/GDPR?")}
            className="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
          />
          <button
            type="submit"
            className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
          >
            {tr("Poser la question", "Ask Tutor")}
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

      {data?.modules && (
        <Card className="p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-sm text-slate-900">
              {tr("Cours liés à chaque module de la plateforme", "Courses linked to each platform module")}
            </h3>
            <span className="text-xs text-slate-500">
              {tr("Filtrez les leçons par outil ou ouvrez directement le module", "Filter lessons by tool or open the module directly")}
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setSelectedModule("all")}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold ${
                selectedModule === "all" ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {tr("Tous les modules", "All modules")}
            </button>
            {data.modules.map((m) => (
              <button
                key={m.key}
                type="button"
                onClick={() => setSelectedModule(m.key)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold ${
                  selectedModule === m.key ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </Card>
      )}

      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setSelectedTheme("all")}
          className={`px-3 py-1.5 rounded-xl text-xs font-semibold ${
            selectedTheme === "all" ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-700"
          }`}
        >
          {tr("Tous les thèmes", "All themes")} ({data?.lessons.length ?? 0})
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

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filteredLessons.map((l) => (
          <Card key={l.id} className="p-5 flex flex-col justify-between space-y-3">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2 text-[11px] flex-wrap">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <Badge variant="indigo">{l.level}</Badge>
                  {l.module_label && <Badge variant="slate">{l.module_label}</Badge>}
                </div>
                <span className="text-slate-500">{l.duration_minutes} min • {tr("validé", "verified")} {l.validated_at}</span>
              </div>
              <h4 className="font-bold text-sm text-slate-900 flex items-start gap-2">
                <BookOpen className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                <span>{l.title}</span>
              </h4>
              <p className="text-xs text-slate-600 leading-relaxed whitespace-pre-line">{l.content_md}</p>
              {l.key_points && l.key_points.length > 0 && (
                <ul className="space-y-1 bg-slate-50 rounded-xl p-2.5 border border-slate-100 text-[11px] text-slate-700">
                  {l.key_points.map((kp, i) => (
                    <li key={i}>• {kp}</li>
                  ))}
                </ul>
              )}
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-100">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <a
                  href={l.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 hover:underline"
                >
                  {tr("Source", "Source")}: {l.source_name} <ExternalLink className="w-3 h-3" />
                </a>
                {l.module_href && (
                  <Link
                    href={l.module_href}
                    className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:underline"
                  >
                    {tr("Ouvrir le module", "Open module")} <ArrowRight className="w-3 h-3" />
                  </Link>
                )}
              </div>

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

      <Card className="p-6 space-y-3">
        <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-emerald-600" />
          {tr("Ma Charte Personnelle de Sécurité (FR-T10)", "My Personal Security Charter (FR-T10)")}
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
          {tr("Signer ma charte personnelle", "Sign my personal charter")}
        </button>
      </Card>

      <div id="legal-training">
        <Card className="p-6 space-y-5">
        <div>
          <h3 className="font-bold text-lg text-slate-900 flex items-center gap-2">
            <Scale className="w-5 h-5 text-indigo-600" />
            {tr("Cours Pédagogique : RGPD, Délai de 30 jours & Cas de Signalement", "Legal Course: GDPR, 30-Day Deadline & Reporting Cases")}
          </h3>
          <p className="text-xs text-slate-600 mt-1">
            {tr(
              "Comprendre quand utiliser les Lettres RGPD, comment fonctionne le délai légal de traitement, et quand passer aux Signalements.",
              "Understand when to send GDPR Letters, how the statutory processing deadline works, and when to escalate to Reports."
            )}
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-4 text-xs">
          <div className="p-4 rounded-2xl border border-indigo-200 bg-indigo-50/60 space-y-2">
            <div className="font-bold text-indigo-950 flex items-center gap-1.5">
              <FileText className="w-4 h-4 text-indigo-600" />
              {tr("1. Lettre RGPD / Loi 2004-63", "1. GDPR / Law 2004-63 Letter")}
            </div>
            <p className="text-slate-700 leading-relaxed">
              {tr(
                "Destinataire : le DPO ou responsable du site exposant vos données. Sert à demander l'effacement (Art. 17), l'accès (Art. 15), la rectification (Art. 16), l'opposition (Art. 21) ou le déréférencement.",
                "Recipient: the website's DPO or controller. Used to request erasure (Art. 17), access (Art. 15), rectification (Art. 16), objection (Art. 21), or delisting."
              )}
            </p>
            <Link href="/letters" className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline">
              {tr("Aller à Lettres RGPD", "Go to GDPR Letters")} <ArrowRight className="w-3 h-3" />
            </Link>
          </div>

          <div className="p-4 rounded-2xl border border-amber-200 bg-amber-50/70 space-y-2">
            <div className="font-bold text-amber-950 flex items-center gap-1.5">
              <Clock className="w-4 h-4 text-amber-600" />
              {tr("2. Délai légal de 30 jours & Re-vérifier", "2. 30-Day Deadline & Re-check")}
            </div>
            <p className="text-slate-700 leading-relaxed">
              {tr(
                "Le compteur de 30 jours démarre dès l'envoi et représente le délai légal accordé au destinataire pour traiter votre demande (RGPD Art. 12.3). Le bouton Re-vérifier ouvre le lien source pour contrôler si la donnée vous concernant apparaît encore.",
                "The 30-day clock starts on send and represents the legal response window for the recipient (GDPR Art. 12.3). Re-check opens the source link to verify whether your exposed data still appears."
              )}
            </p>
          </div>

          <div className="p-4 rounded-2xl border border-rose-200 bg-rose-50/60 space-y-2">
            <div className="font-bold text-rose-950 flex items-center gap-1.5">
              <FolderLock className="w-4 h-4 text-rose-600" />
              {tr("3. Signalements & Escalade", "3. Reports & Escalation")}
            </div>
            <p className="text-slate-700 leading-relaxed">
              {tr(
                "Destinataires vérifiés : INPDP, CNIL, TunCERT, Cybercriminalité, Meta, Google. Utilisé soit en urgence directe (usurpation, contenu intime, harcèlement, fuite, fraude), soit en escalade une fois les 30 jours de la lettre expirés.",
                "Verified recipients: INPDP, CNIL, TunCERT, Cybercrime Unit, Meta, Google. Used either immediately (impersonation, intimate content, harassment, breach, fraud) or as escalation after a letter's 30-day deadline expires."
              )}
            </p>
            <Link href="/reports" className="inline-flex items-center gap-1 font-semibold text-rose-700 hover:underline">
              {tr("Aller à Signalements", "Go to Reports")} <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
        </div>

        <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs space-y-1.5">
          <div className="font-bold text-slate-900">
            {tr("Les 6 cas d'utilisation de Signalements :", "The 6 Reporting Cases:")}
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2 text-slate-700">
            <div>• <strong>{tr("Escalade après 30j :", "Post-30d escalation:")}</strong> {tr("lettre expirée sans réponse → INPDP / CNIL", "expired unanswered letter → INPDP / CNIL")}</div>
            <div>• <strong>{tr("Usurpation d'identité :", "Impersonation:")}</strong> {tr("faux profil public → Meta / Google / Cybercriminalité", "fake public profile → Meta / Google / Cybercrime")}</div>
            <div>• <strong>{tr("Contenu intime non consenti :", "Non-consensual intimate content:")}</strong> {tr("retrait prioritaire urgent sans attendre 30j", "priority urgent takedown without waiting 30d")}</div>
            <div>• <strong>{tr("Cyberharcèlement :", "Cyberbullying:")}</strong> {tr("noter l'URL et les faits avant blocage → Plateforme / Autorité", "record URL & facts before blocking → Platform / Authority")}</div>
            <div>• <strong>{tr("Fuite de données :", "Data breach:")}</strong> {tr("compromission de compte/base → INPDP / TunCERT", "compromised data → INPDP / TunCERT")}</div>
            <div>• <strong>{tr("Fraude / Hameçonnage :", "Fraud / Phishing:")}</strong> {tr("campagne d'escroquerie → TunCERT / Google", "scam campaign → TunCERT / Google")}</div>
          </div>
        </div>

        <div className="rounded-xl bg-emerald-50/70 border border-emerald-200 p-4 text-xs space-y-2">
          <div className="font-bold text-emerald-950">
            {tr("Comment envoyer réellement le dossier à l'INPDP ?", "How do you actually send the dossier to INPDP?")}
          </div>
          <p className="text-slate-700">
            {tr(
              "Dans le module Signalements, le dépôt réel reste volontairement entre vos mains (aucun envoi automatique externe) :",
              "In the Reports module, real submission intentionally remains under your direct control (no automatic external dispatch):"
            )}
          </p>
          <ol className="list-decimal list-inside space-y-1 text-slate-700">
            <li>
              {tr(
                "Cliquez sur « Copier le texte », « Télécharger .txt » ou directement « Envoyer par Email » (pré-rempli avec contact@inpdp.nat.tn).",
                "Click 'Copy text', 'Download .txt', or directly 'Send via Email' (pre-addressed to contact@inpdp.nat.tn)."
              )}
            </li>
            <li>
              {tr(
                "Vous pouvez aussi cliquer sur « Ouvrir le portail officiel » ou consulter l'onglet « Annuaire vérifié » (https://www.inpdp.nat.tn/) pour déposer votre demande.",
                "You can also click 'Open official portal' or open the 'Verified directory' tab (https://www.inpdp.nat.tn/) to submit your request."
              )}
            </li>
          </ol>
        </div>
        </Card>
      </div>

      {legalTraining && (
        <Card className="p-6 space-y-4">
          <div>
            <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
              <Scale className="w-5 h-5 text-indigo-600" />
              {tr("Formation Légale, DPIA & Registre de Traitements (RGPD / Loi 2004-63)", "Legal Training, DPIA & Processing Register (GDPR / Law 2004-63)")}
            </h3>
            <p className="text-xs text-slate-600 mt-1">
              {tr(
                "Étude de cas pratique : comment PrivacyGuard AI applique la minimisation, la base légale et la rétention limitée.",
                "Practical case study: how PrivacyGuard AI enforces data minimization, legal basis, and limited retention."
              )}
            </p>
          </div>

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
        </Card>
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
