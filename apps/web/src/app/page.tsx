"use client";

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

export default function CommandCenterPage() {
  const { t } = useI18n();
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
      pushToast(err instanceof Error ? err.message : "Échec de connexion", "error");
    }
  };

  const handleSignup = async () => {
    try {
      const res = await apiClient.signup(email, password, 2000);
      setStoredToken(res.access_token);
      window.location.reload();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Échec de création", "error");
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
      wp: "C1",
      title: "Lettres RGPD / Loi 2004-63 & Suivi",
      desc: "Assemblage Jinja2 FR/EN/AR, assistant DPO, envoi confirmé ou copie, suivi 30 jours et re-vérification.",
      icon: FileText,
      tone: "indigo" as const,
      stat: metrics ? `${metrics.lettersCount} demande(s)` : "Prêt",
    },
    {
      href: "/reports",
      wp: "C2",
      title: "Signalements, Escalade & Dossier Preuves",
      desc: "Annuaire vérifié et daté (INPDP, CNIL, TunCERT, Meta, Google), validation humaine obligatoire, export SHA-256.",
      icon: FolderLock,
      tone: "slate" as const,
      stat: metrics ? `${metrics.reportsCount} dossier(s)` : "Prêt",
    },
    {
      href: "/forms",
      wp: "C3 + C4",
      title: "Analyseur de Formulaires & Extension MV3",
      desc: "Audit de minimisation, dark patterns, politique de confidentialité, alias email et garantie zéro saisie collectée.",
      icon: ClipboardCheck,
      tone: "emerald" as const,
      stat: metrics ? `${metrics.formsCount} audit(s)` : "0 saisie lue",
    },
    {
      href: "/tutor",
      wp: "C5",
      title: "Tuteur Vie Privée & RAG Sourcé",
      desc: "Test de positionnement sur 7 thèmes, 21 micro-leçons certifiées, répétition espacée, charte et assistant RAG cité.",
      icon: GraduationCap,
      tone: "indigo" as const,
      stat: metrics ? `${metrics.tutorCompleted}/${metrics.tutorTotal} leçons` : "21 leçons",
    },
    {
      href: "/simulation",
      wp: "C6",
      title: "Simulation Phishing Éthique",
      desc: "Consentement dédié, marques fictives, page d'entraînement à collecte nulle, débriefing et arrêt/purge instantané.",
      icon: MailWarning,
      tone: "amber" as const,
      stat: metrics ? `${metrics.simulationsCount} exercice(s)` : "Gate G9",
    },
    {
      href: "/fraud",
      wp: "C7",
      title: "Inspecteur & Triage de Fraude",
      desc: "Analyse SMS, .eml/.msg ou capture, plan « J'ai déjà cliqué », signalement assisté et lien Tuteur en 1 clic.",
      icon: ShieldAlert,
      tone: "rose" as const,
      stat: "Mode sans rétention",
    },
    {
      href: "/compliance",
      wp: "C8",
      title: "Éthique, DPIA & Registre de Traitements",
      desc: "Contrôle des gates Phase-0, signature du protocole éthique, registre Spec 2.2 et cartographie légale.",
      icon: Scale,
      tone: "emerald" as const,
      stat: metrics?.ethicsSigned ? "G9 signé" : "G9 en attente",
    },
  ];

  return (
    <div className="space-y-6">
      {/* Hero Header */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 text-white p-6 sm:p-8 shadow-xl">
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-medium text-indigo-200">
              <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
              <span>Next.js 15 • FastAPI • Supabase + pgvector • Extension MV3</span>
            </div>
            <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              {t("appTitle")} — Espace Produit, Sensibilisation & Conformité
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              Agissez sur vos droits numériques, auditez vos formulaires sans exposer vos saisies, formez-vous avec
              le tuteur adaptatif et triez les messages suspects en toute sécurité.
            </p>
          </div>

          {metrics && (
            <div className="flex flex-col gap-2 shrink-0 bg-white/5 border border-white/10 rounded-2xl p-4 min-w-[220px]">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-300">API FastAPI</span>
                <span className="inline-flex items-center gap-1 text-emerald-300 font-semibold">
                  <CheckCircle2 className="w-3.5 h-3.5" /> {metrics.healthOk ? "En ligne" : "Hors ligne"}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-300">Base</span>
                <span className="font-mono text-indigo-200">{metrics.dbBackend}</span>
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-300">Protocole G9</span>
                <span className={metrics.ethicsSigned ? "text-emerald-300 font-semibold" : "text-amber-300 font-semibold"}>
                  {metrics.ethicsSigned ? "Signé" : "À signer (C8)"}
                </span>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Onboarding / Auth Card if not signed in */}
      {!hasToken ? (
        <div className="grid md:grid-cols-2 gap-6">
          <Card className="p-6 space-y-4">
            <div className="flex items-center gap-2 font-bold text-slate-900">
              <Lock className="w-5 h-5 text-indigo-600" />
              <h3>Accéder à votre espace sécurisé</h3>
            </div>
            <p className="text-sm text-slate-600">{t("authPrompt")}</p>
            <form onSubmit={handleLogin} className="space-y-3">
              <input
                type="email"
                required
                placeholder="email@exemple.tn"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Mot de passe (8+ caractères)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  className="flex-1 py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
                >
                  Connexion
                </button>
                <button
                  type="button"
                  onClick={handleSignup}
                  className="py-2.5 px-4 rounded-xl border border-slate-300 hover:bg-slate-50 text-sm font-semibold"
                >
                  Inscription
                </button>
              </div>
            </form>
            <div className="pt-3 border-t border-slate-100">
              <button
                onClick={handleDemo}
                className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm"
              >
                {t("demoLogin")} (Persona synthétique 18+)
              </button>
            </div>
          </Card>

          <Card className="p-6 bg-slate-50/70 space-y-3">
            <h3 className="font-bold text-slate-900">Architecture Modulaire C0–C8</h3>
            <ul className="space-y-2.5 text-sm text-slate-700">
              <li>• <strong>C1 Lettres légales :</strong> Modèles RGPD (Art. 15–21), déréférencement et Loi tunisienne 2004-63 / INPDP.</li>
              <li>• <strong>C2 Signalements & Preuves :</strong> Contacts vérifiés/datés, empreinte SHA-256 et validation humaine obligatoire.</li>
              <li>• <strong>C3/C4 Formulaires & Extension MV3 :</strong> Audit sans jamais lire ou transmettre les valeurs saisies.</li>
              <li>• <strong>C5 Tuteur RAG :</strong> 21 micro-leçons sourcées, test de placement et répétition espacée.</li>
              <li>• <strong>C6/C7/C8 :</strong> Simulation éthique à collecte nulle, triage fraude et gouvernance DPIA.</li>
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
                  <strong>Gate G9 (FR-P15) :</strong> Le protocole éthique de simulation attend la signature du superviseur avant le lancement d&apos;une simulation.
                </span>
              </div>
              <Link
                href="/compliance"
                className="px-3.5 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
              >
                Signer dans Conformité (C8)
              </Link>
            </div>
          )}

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {modules.map((m) => {
              const Icon = m.icon;
              return (
                <Link key={m.href} href={m.href} className="group block">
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
                      <span>Ouvrir l&apos;outil</span>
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
