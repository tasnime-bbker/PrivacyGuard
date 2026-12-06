"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  FileText,
  FolderLock,
  ClipboardCheck,
  GraduationCap,
  MailWarning,
  ShieldAlert,
  Scale,
  ArrowRight,
  Lock,
  Sparkles,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import { apiClient, apiFetch, getStoredToken, setStoredToken } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { Badge, Card, useToast } from "@/components/ui";

interface OverviewMetrics {
  lettersCount: number;
  reportsCount: number;
  formsCount: number;
  tutorCompleted: number;
  tutorTotal: number;
  simulationsCount: number;
  ethicsSigned: boolean;
  healthOk: boolean;
  dbBackend: string;
}

function CommandCenterPage() {
  const { t, tr } = useI18n();
  const { pushToast } = useToast();
  const [hasToken, setHasToken] = useState(false);
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  useEffect(() => {
    const token = getStoredToken();
    setHasToken(Boolean(token));
    const load = async () => {
      try {
        const health = await apiClient.health();
        const compliance = await apiFetch<{ simulation_ethics_signed: boolean }>("/api/v1/compliance/overview");
        if (!token) {
          setMetrics({
            lettersCount: 0,
            reportsCount: 0,
            formsCount: 0,
            tutorCompleted: 0,
            tutorTotal: 21,
            simulationsCount: 0,
            ethicsSigned: compliance.simulation_ethics_signed,
            healthOk: health.status === "ok",
            dbBackend: health.database_backend,
          });
          return;
        }
        const [letters, reports, forms, tutor, sims] = await Promise.all([
          apiFetch<unknown[]>("/api/v1/letters"),
          apiFetch<unknown[]>("/api/v1/reports"),
          apiFetch<unknown[]>("/api/v1/forms/history"),
          apiFetch<{ completed_count: number; total_lessons: number }>("/api/v1/tutor/catalogue"),
          apiFetch<{ messages: unknown[] }>("/api/v1/simulation/inbox"),
        ]);
        setMetrics({
          lettersCount: letters.length,
          reportsCount: reports.length,
          formsCount: forms.length,
          tutorCompleted: tutor.completed_count,
          tutorTotal: tutor.total_lessons,
          simulationsCount: sims.messages.length,
          ethicsSigned: compliance.simulation_ethics_signed,
          healthOk: health.status === "ok",
          dbBackend: health.database_backend,
        });
      } catch {
        setMetrics(null);
      }
    };
    load();
  }, []);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiClient.login(email, password);
      setStoredToken(res.access_token);
      window.location.reload();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Échec de connexion", "Sign-in failed"), "error");
    }
  };

  const handleSignup = async () => {
    try {
      const res = await apiClient.signup(email, password, 2000);
      setStoredToken(res.access_token);
      window.location.reload();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Échec de création", "Sign-up failed"), "error");
    }
  };

  const handleDemo = async () => {
    const res = await apiClient.demoLogin();
    setStoredToken(res.access_token);
    window.location.reload();
  };

  const modules = [
    {
      href: "/letters",
      wp: tr("Droits & Lettres", "Rights & Letters"),
      title: tr("Lettres RGPD / Loi 2004-63 & Suivi", "GDPR / Law 2004-63 Letters & Tracking"),
      desc: tr(
        "Assemblage Jinja2 FR/EN/AR, assistant DPO, envoi confirmé ou copie, suivi 30 jours et re-vérification.",
        "Local Jinja2 FR/EN/AR assembly, DPO assistant, confirmed send or copy, 30-day deadline tracker, and re-check."
      ),
      icon: FileText,
      tone: "indigo" as const,
      stat: metrics ? `${metrics.lettersCount} ${tr("demande(s)", "request(s)")}` : tr("Prêt", "Ready"),
    },
    {
      href: "/reports",
      wp: tr("Signalements", "Reports"),
      title: tr("Signalements, Escalade & Annuaire", "Reports, Escalation & Directory"),
      desc: tr(
        "Annuaire vérifié (INPDP, CNIL, TunCERT, Meta, Google), rédaction assistée et envoi par texte, .txt, email ou portail.",
        "Verified directory (INPDP, CNIL, TunCERT, Meta, Google), assisted drafting, and export via text, .txt, email, or portal."
      ),
      icon: FolderLock,
      tone: "slate" as const,
      stat: metrics ? `${metrics.reportsCount} ${tr("dossier(s)", "dossier(s)")}` : tr("Prêt", "Ready"),
    },
    {
      href: "/forms",
      wp: tr("Formulaires", "Forms"),
      title: tr("Analyseur de Formulaires & Extension MV3", "Form Analyzer & MV3 Extension"),
      desc: tr(
        "Audit de minimisation, dark patterns, politique de confidentialité, alias email et garantie zéro saisie collectée.",
        "Minimization audit, dark patterns, privacy policy summary, email aliases, and zero typed-value collection."
      ),
      icon: ClipboardCheck,
      tone: "emerald" as const,
      stat: metrics ? `${metrics.formsCount} ${tr("audit(s)", "audit(s)")}` : tr("0 saisie lue", "0 values read"),
    },
    {
      href: "/tutor",
      wp: tr("Tuteur", "Tutor"),
      title: tr("Tuteur Vie Privée & RAG Sourcé", "Privacy Tutor & Grounded RAG"),
      desc: tr(
        "Cours liés à chaque module, droits RGPD, délais de 30 jours, cas de signalement, test de niveau et assistant RAG cité.",
        "Courses linked to every module, GDPR rights, 30-day deadlines, reporting cases, placement test, and cited RAG assistant."
      ),
      icon: GraduationCap,
      tone: "indigo" as const,
      stat: metrics ? `${metrics.tutorCompleted}/${metrics.tutorTotal} ${tr("leçons", "lessons")}` : tr("Leçons", "Lessons"),
    },
    {
      href: "/simulation",
      wp: tr("Simulation", "Simulation"),
      title: tr("Simulation Phishing Éthique", "Ethical Phishing Simulation"),
      desc: tr(
        "Consentement dédié, marques fictives, page d'entraînement à collecte nulle, débriefing et arrêt/purge instantané.",
        "Dedicated consent, fictional brands, zero-collection training landing page, debrief, and instant stop/purge."
      ),
      icon: MailWarning,
      tone: "amber" as const,
      stat: metrics ? `${metrics.simulationsCount} ${tr("exercice(s)", "drill(s)")}` : tr("Protocole éthique", "Ethics protocol"),
    },
    {
      href: "/fraud",
      wp: tr("Fraude", "Fraud"),
      title: tr("Inspecteur & Triage de Fraude", "Fraud Triage & Inspector"),
      desc: tr(
        "Analyse SMS, .eml/.msg ou capture, plan « J'ai déjà cliqué », signalement assisté et lien Tuteur en 1 clic.",
        "Analyze SMS, .eml/.msg or screenshot, 'I already clicked' emergency plan, assisted reporting, and 1-click Tutor link."
      ),
      icon: ShieldAlert,
      tone: "rose" as const,
      stat: tr("Mode sans rétention", "No-retention mode"),
    },
    {
      href: "/tutor#legal-training",
      wp: tr("Conformité & DPIA", "Legal & DPIA"),
      title: tr("Formation Légale, DPIA & Registre", "Legal Training, DPIA & Register"),
      desc: tr(
        "Cartographie RGPD / Loi 2004-63 / Décret-loi 2022-54 et registre des traitements intégrés au Tuteur.",
        "GDPR / Law 2004-63 / Decree-Law 2022-54 legal mapping and processing register embedded in Tutor."
      ),
      icon: Scale,
      tone: "emerald" as const,
      stat: metrics?.ethicsSigned ? tr("Protocole signé", "Protocol signed") : tr("Protocole requis", "Protocol required"),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 text-white p-6 sm:p-8 shadow-xl">
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-medium text-indigo-200">
              <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
              <span>Next.js 15 • FastAPI • Supabase + pgvector • MV3 Extension</span>
            </div>
            <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              {t("appTitle")} — {t("subtitle")}
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              {tr(
                "Agissez sur vos droits numériques, auditez vos formulaires sans exposer vos saisies, formez-vous avec le tuteur adaptatif et triez les messages suspects en toute sécurité.",
                "Exercise your digital rights, audit web forms without exposing typed inputs, learn with the adaptive tutor, and safely triage suspicious messages."
              )}
            </p>
          </div>

          {metrics && (
            <div className="flex flex-col gap-2 shrink-0 bg-white/5 border border-white/10 rounded-2xl p-4 min-w-[220px]">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-300">FastAPI</span>
                <span className="inline-flex items-center gap-1 text-emerald-300 font-semibold">
                  <CheckCircle2 className="w-3.5 h-3.5" /> {metrics.healthOk ? tr("En ligne", "Online") : tr("Hors ligne", "Offline")}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-300">{tr("Base", "Database")}</span>
                <span className="font-mono text-indigo-200">{metrics.dbBackend}</span>
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-300">{tr("Protocole G9", "Protocol G9")}</span>
                <span className={metrics.ethicsSigned ? "text-emerald-300 font-semibold" : "text-amber-300 font-semibold"}>
                  {metrics.ethicsSigned ? tr("Signé", "Signed") : tr("À signer", "Pending")}
                </span>
              </div>
            </div>
          )}
        </div>
      </div>

      {!hasToken ? (
        <div className="grid md:grid-cols-2 gap-6">
          <Card className="p-6 space-y-4">
            <div className="flex items-center gap-2 font-bold text-slate-900">
              <Lock className="w-5 h-5 text-indigo-600" />
              <h3>{tr("Accéder à votre espace sécurisé", "Access your secure workspace")}</h3>
            </div>
            <p className="text-sm text-slate-600">{t("authPrompt")}</p>
            <form onSubmit={handleLogin} className="space-y-3">
              <input
                type="email"
                required
                placeholder={tr("email@exemple.tn", "email@example.com")}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder={tr("Mot de passe (8+ caractères)", "Password (8+ characters)")}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  className="flex-1 py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
                >
                  {tr("Connexion", "Sign in")}
                </button>
                <button
                  type="button"
                  onClick={handleSignup}
                  className="py-2.5 px-4 rounded-xl border border-slate-300 hover:bg-slate-50 text-sm font-semibold"
                >
                  {tr("Inscription", "Sign up")}
                </button>
              </div>
            </form>
            <div className="pt-3 border-t border-slate-100">
              <button
                onClick={handleDemo}
                className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm"
              >
                {t("demoLogin")} ({tr("Persona synthétique 18+", "Synthetic 18+ persona")})
              </button>
            </div>
          </Card>

          <Card className="p-6 bg-slate-50/70 space-y-3">
            <h3 className="font-bold text-slate-900">{tr("Modules Fonctionnels", "Functional Modules")}</h3>
            <ul className="space-y-2.5 text-sm text-slate-700">
              <li>• <strong>{tr("Lettres RGPD / INPDP :", "GDPR / INPDP Letters:")}</strong> {tr("Modèles RGPD (Art. 15–21), déréférencement et Loi tunisienne 2004-63.", "GDPR (Art. 15–21), delisting, and Tunisian Law 2004-63 templates.")}</li>
              <li>• <strong>{tr("Signalements & Preuves :", "Reports & Evidence:")}</strong> {tr("Contacts vérifiés/datés, brouillons prêts à copier, télécharger (.txt) ou envoyer par email.", "Verified/dated contacts and drafts ready to copy, download (.txt), or email.")}</li>
              <li>• <strong>{tr("Analyseur de Formulaires :", "Form Analyzer:")}</strong> {tr("Audit sans jamais lire ou transmettre les valeurs saisies.", "Form audit without ever reading or transmitting typed values.")}</li>
              <li>• <strong>{tr("Tuteur Vie Privée :", "Privacy Tutor:")}</strong> {tr("Cours liés à chaque module, test de placement, répétition espacée et formation légale.", "Per-module courses, placement test, spaced repetition, and legal training.")}</li>
              <li>• <strong>{tr("Simulation Phishing & Fraude :", "Phishing Simulation & Fraud:")}</strong> {tr("Simulation éthique à collecte nulle et triage de messages suspects.", "Zero-collection ethical phishing simulation and suspicious message triage.")}</li>
            </ul>
          </Card>
        </div>
      ) : (
        <>
          {metrics && !metrics.ethicsSigned && (
            <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-2xl bg-amber-50 border border-amber-200 text-sm text-amber-950">
              <div className="flex items-center gap-2.5">
                <AlertCircle className="w-5 h-5 text-amber-600 shrink-0" />
                <span>
                  <strong>{tr("Protocole éthique requis :", "Ethics protocol required:")}</strong>{" "}
                  {tr(
                    "Le protocole éthique de simulation attend la signature du superviseur avant le lancement d'une simulation.",
                    "The simulation ethics protocol requires supervisor sign-off before launching a simulation."
                  )}
                </span>
              </div>
              <Link
                href="/simulation"
                className="px-3.5 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
              >
                {tr("Signer dans Simulation", "Sign in Simulation")}
              </Link>
            </div>
          )}

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {modules.map((m) => {
              const Icon = m.icon;
              return (
                <Link key={`${m.wp}-${m.href}`} href={m.href} className="group block">
                  <Card className="p-5 h-full flex flex-col justify-between hover:border-indigo-300">
                    <div className="space-y-3">
                      <div className="flex items-center justify-between">
                        <div className="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center group-hover:bg-indigo-600 group-hover:text-white transition-colors">
                          <Icon className="w-5 h-5" />
                        </div>
                        <Badge variant={m.tone}>{m.wp} • {m.stat}</Badge>
                      </div>
                      <h3 className="font-bold text-slate-900 group-hover:text-indigo-600 transition-colors">
                        {m.title}
                      </h3>
                      <p className="text-xs text-slate-600 leading-relaxed">{m.desc}</p>
                    </div>
                    <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs font-semibold text-indigo-600">
                      <span>{tr("Ouvrir l'outil", "Open tool")}</span>
                      <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
                    </div>
                  </Card>
                </Link>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

export default function WrappedCommandCenterPage() {
  return (
    <CWorkspaceShell>
      <CommandCenterPage />
    </CWorkspaceShell>
  );
}
