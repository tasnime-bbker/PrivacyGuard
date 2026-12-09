"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Search,
  FileText,
  FolderLock,
  ShieldAlert,
  GraduationCap,
  UserCheck,
  ArrowRight,
  Scale,
} from "lucide-react";
import { apiClient, apiFetch, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { Badge, Card } from "@/components/ui";

interface OverviewMetrics {
  lettersCount: number;
  reportsCount: number;
  formsCount: number;
  tutorCompleted: number;
  tutorTotal: number;
  simulationsCount: number;
  ethicsSigned: boolean;
}

function CommandCenterPage() {
  const { tr } = useI18n();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const me = await apiClient.me();
        setUser(me);
        const [compliance, letters, reports, forms, tutor, sims] = await Promise.all([
          apiFetch<{ simulation_ethics_signed: boolean }>("/api/v1/compliance/overview"),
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
        });
      } catch {
        setMetrics(null);
      }
    };
    void load();
  }, []);

  const cards = [
    {
      href: "/check",
      tag: tr("Section 01 · Self-Search & Actions", "Section 01 · Self-Search & Actions"),
      title: tr("Recherche perso, Mot de passe & Scraping", "Personal Search, Password & Scraping"),
      desc: tr(
        "Analysez votre exposition web, vérifiez vos mots de passe (k-anonymat), scrapez vos profils confirmés puis agissez.",
        "Audit your public footprint, check password leaks, scrape confirmed accounts, and act on findings."
      ),
      icon: Search,
      stat: tr("Démarrer un scan", "Run a scan"),
    },
    {
      href: "/letters",
      tag: tr("Passage à l'action · Droits", "Action Flow · Rights"),
      title: tr("Lettres RGPD / INPDP & Suivi 30 j", "GDPR / INPDP Letters & 30d Tracking"),
      desc: tr(
        "Générez vos demandes d'effacement/accès fondées sur des preuves et suivez les délais légaux.",
        "Draft evidence-backed erasure/access requests and monitor 30-day legal deadlines."
      ),
      icon: FileText,
      stat: metrics ? `${metrics.lettersCount} ${tr("lettre(s)", "letter(s)")}` : "—",
    },
    {
      href: "/reports",
      tag: tr("Passage à l'action · Autorités", "Action Flow · Authorities"),
      title: tr("Signalements & Preuves vérifiées", "Reports & Verified Directory"),
      desc: tr(
        "Déposez des signalements validés humainement vers l'INPDP, TunCERT, CNIL ou plateformes.",
        "Prepare human-validated reports for INPDP, TunCERT, CNIL, or platform safety portals."
      ),
      icon: FolderLock,
      stat: metrics ? `${metrics.reportsCount} ${tr("signalement(s)", "report(s)")}` : "—",
    },
    {
      href: "/fraud",
      tag: tr("Section 02 · Agent Anti-Fraude", "Section 02 · Fraud Agent"),
      title: tr("Inspecteur de Fraude (Email / Msg / Formulaire)", "Fraud Inspector (Email / Msg / Form)"),
      desc: tr(
        "Détecte les parties suspectes (objet, émetteur, corps, liens, champs) et identifie le type d'attaque avec score.",
        "Pinpoints suspicious parts across emails, messages, links, and forms with attack classification and risk score."
      ),
      icon: ShieldAlert,
      stat: metrics ? `${metrics.formsCount} ${tr("formulaire(s) audités", "audited forms")}` : "0–100",
    },
    {
      href: "/tutor",
      tag: tr("Section 03 · Apprentissage", "Section 03 · Learning"),
      title: tr("Tuteur Vie Privée & Lab Phishing", "Privacy Tutor & Phishing Lab"),
      desc: tr(
        "24 leçons, quiz diversifiés, assistant IA interactif et 8 scénarios de simulation phishing intégrés.",
        "24 lessons, multi-question quizzes, interactive AI tutor, and 8 phishing simulation drills."
      ),
      icon: GraduationCap,
      stat: metrics ? `${metrics.tutorCompleted}/${metrics.tutorTotal} ${tr("leçons", "lessons")}` : "24",
    },
    {
      href: "/account",
      tag: tr("Section 04 · Mon Compte", "Section 04 · Account"),
      title: tr("Gestion des données personnelles", "Personal Account & Security"),
      desc: tr(
        "Modifiez vos coordonnées, identifiants utilisés pour vos démarches, sécurité MFA, exports et suppression.",
        "Create, update, or delete your personal profile details, MFA security, exports, and account purge."
      ),
      icon: UserCheck,
      stat: user?.email || tr("Profil personnel", "Personal profile"),
    },
  ];

  return (
    <div className="space-y-6 pg-animate-up">
      <div className="rounded-3xl border-2 border-slate-900 dark:border-teal-500/40 bg-[#0f1722] text-white p-6 sm:p-8 shadow-[6px_6px_0_#0f766e] flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="space-y-2 max-w-2xl">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="indigo">{tr("Session authentifiée", "Authenticated workspace")}</Badge>
            <Badge variant="emerald">{user?.display_name || user?.email || ""}</Badge>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white">
            {tr("Tableau de bord PrivacyGuard AI", "PrivacyGuard AI Workspace")}
          </h1>
          <p className="text-sm text-slate-300 leading-relaxed">
            {tr(
              "Toutes vos actions sont directement liées à votre compte authentifié, sans aucune donnée synthétique.",
              "All your scans, fraud checks, legal actions, and learning metrics are tied directly to your authenticated account."
            )}
          </p>
        </div>

        <Link
          href="/compliance"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#c7f241] text-slate-950 font-bold text-xs border-2 border-slate-900 shrink-0 hover:scale-[1.02] transition-transform"
        >
          <Scale className="w-4 h-4" />
          {tr("Conformité DPIA & Registre", "Compliance DPIA & Register")}
        </Link>
      </div>

      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <Link key={c.href} href={c.href} className="group block">
              <Card className="p-5 h-full flex flex-col justify-between gap-4 border-2 border-slate-900 dark:border-slate-700 hover:-translate-y-1 transition-all">
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="w-10 h-10 rounded-xl bg-[#0f1722] dark:bg-teal-950 text-[#c7f241] flex items-center justify-center border border-teal-500/30">
                      <Icon className="w-5 h-5" />
                    </div>
                    <Badge variant="slate">{c.stat}</Badge>
                  </div>
                  <div>
                    <div className="text-[11px] font-bold uppercase tracking-wide text-[#0f766e] dark:text-teal-400">{c.tag}</div>
                    <h3 className="text-base font-extrabold text-slate-900 mt-0.5 group-hover:text-[#0f766e] dark:group-hover:text-teal-400 transition-colors">
                      {c.title}
                    </h3>
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">{c.desc}</p>
                </div>
                <div className="flex items-center gap-1 text-xs font-bold text-slate-900">
                  {tr("Ouvrir", "Open")} <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                </div>
              </Card>
            </Link>
          );
        })}
      </div>
    </div>
  );
}

export default function WrappedHubPage() {
  return (
    <CWorkspaceShell>
      <CommandCenterPage />
    </CWorkspaceShell>
  );
}
