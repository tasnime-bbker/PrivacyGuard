"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Scale, UserRound } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ToolDirectory } from "@/components/ToolDirectory";
import { apiFetch, type TutorCatalogue, type UserProfile } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

type WorkspaceActivity = {
  letters?: number;
  reports?: number;
  forms?: number;
  lessons?: string;
  simulations?: number;
  ethicsSigned?: boolean;
};

function WorkspaceOverview({ user }: { user: UserProfile }) {
  const { tr } = useI18n();
  const [activity, setActivity] = useState<WorkspaceActivity | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const options: RequestInit = { signal: controller.signal, cache: "no-store" };
    void Promise.allSettled([
      apiFetch<unknown[]>("/api/v1/letters", options),
      apiFetch<unknown[]>("/api/v1/reports", options),
      apiFetch<unknown[]>("/api/v1/forms/history", options),
      apiFetch<Pick<TutorCatalogue, "completed_count" | "total_lessons">>("/api/v1/tutor/catalogue", options),
      apiFetch<{ messages: unknown[] }>("/api/v1/simulation/inbox", options),
      apiFetch<{ simulation_ethics_signed: boolean }>("/api/v1/compliance/overview", options),
    ]).then(([letters, reports, forms, lessons, simulations, compliance]) => {
      if (controller.signal.aborted) return;
      setActivity({
        letters: letters.status === "fulfilled" ? letters.value.length : undefined,
        reports: reports.status === "fulfilled" ? reports.value.length : undefined,
        forms: forms.status === "fulfilled" ? forms.value.length : undefined,
        lessons: lessons.status === "fulfilled" ? `${lessons.value.completed_count}/${lessons.value.total_lessons}` : undefined,
        simulations: simulations.status === "fulfilled" ? simulations.value.messages.length : undefined,
        ethicsSigned: compliance.status === "fulfilled" ? compliance.value.simulation_ethics_signed : undefined,
      });
    });
    return () => controller.abort();
  }, [user.id]);

  const links = [
    { href: "/letters", label: tr("Lettres", "Letters"), count: activity?.letters },
    { href: "/reports", label: tr("Signalements", "Reports"), count: activity?.reports },
    { href: "/forms", label: tr("Formulaires audités", "Forms audited"), count: activity?.forms },
    { href: "/tutor", label: tr("Leçons terminées", "Lessons completed"), count: activity?.lessons },
    { href: "/tutor?tab=training", label: tr("Simulations reçues", "Simulations received"), count: activity?.simulations },
  ];

  return (
    <section className="workspace-overview" aria-labelledby="workspace-title">
      <header className="workspace-overview-header">
        <div>
          <h2 id="workspace-title">{tr("Mon activité", "My activity")}</h2>
          <p>{user.display_name || user.email}</p>
        </div>
        <div className="workspace-shortcuts">
          <Link href="/account" className="pg-button pg-button-secondary"><UserRound size={17} aria-hidden="true" />{tr("Mon compte", "My account")}</Link>
          <Link href="/compliance" className="pg-button pg-button-secondary"><Scale size={17} aria-hidden="true" />{tr("Conformité", "Compliance")}</Link>
        </div>
      </header>
      <ul className="workspace-metrics" aria-busy={activity === null}>
        {links.map(({ href, label, count }) => (
          <li key={href}>
            <Link href={href}>
              <span>{label}</span>
              <strong>{count ?? <span aria-label={activity ? tr("Indisponible", "Unavailable") : tr("Chargement", "Loading")}>—</span>}</strong>
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
          </li>
        ))}
      </ul>
      {activity?.ethicsSigned === true && (
        <p className="workspace-compliance-status">{tr("Charte de simulation signée", "Simulation ethics charter signed")}</p>
      )}
    </section>
  );
}

export default function ToolsDirectoryPage() {
  const { tr } = useI18n();
  return (
    <AppShell>
      {({ user, scan }) => (
        <main className="directory-page">
          <header className="pg-page-heading">
            <h1>{tr("Les outils PrivacyGuard", "The PrivacyGuard toolkit")}</h1>
          </header>
          {user && <WorkspaceOverview key={user.id} user={user} />}
          <ToolDirectory expanded guest={!user} showResults={Boolean(user) && scan === "ready"} />
        </main>
      )}
    </AppShell>
  );
}
