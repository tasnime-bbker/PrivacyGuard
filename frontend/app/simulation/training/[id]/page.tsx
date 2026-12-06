"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ShieldCheck, ArrowLeft, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

function ZeroCollectTrainingLandingPage() {
  const { tr } = useI18n();
  const params = useParams<{ id: string }>();
  const [dummyUser, setDummyUser] = useState("");
  const [dummyPass, setDummyPass] = useState("");
  const [debrief, setDebrief] = useState<{ inputs_stored: number; clues: string[] } | null>(null);

  const handleTrainingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setDummyUser("");
    setDummyPass("");
    const res = await apiFetch<{ inputs_stored: number; clues: string[] }>(
      `/api/v1/simulation/${params.id}/training-landing`,
      {
        method: "POST",
        body: JSON.stringify({ discarded_preview_only: true }),
      }
    );
    setDebrief(res);
  };

  return (
    <div className="max-w-xl mx-auto space-y-6">
      <Link href="/simulation" className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:underline">
        <ArrowLeft className="w-4 h-4" /> {tr("Retour aux simulations", "Back to simulations")}
      </Link>

      <Card className="p-6 space-y-4 border-amber-200">
        <div className="flex items-center justify-between">
          <Badge variant="amber">[PRIVACYGUARD-SIMULATION]</Badge>
          <Badge variant="emerald">{tr("0 donnée collectée", "0 data collected")}</Badge>
        </div>

        <h2 className="text-xl font-extrabold text-slate-900">
          {tr("Page d'atterrissage pédagogique (Collecte nulle)", "Training Landing Page (Zero Collection)")}
        </h2>
        <p className="text-xs text-slate-600">
          {tr(
            "Cet écran simule une fausse page de connexion. Par conception, tout texte saisi ici est immédiatement détruit dans le navigateur et n'est jamais envoyé ni stocké.",
            "This screen simulates a fake login page. By design, any text typed here is immediately discarded in the browser and is never sent or stored."
          )}
        </p>

        {!debrief ? (
          <form onSubmit={handleTrainingSubmit} className="space-y-3">
            <input
              type="text"
              value={dummyUser}
              onChange={(e) => setDummyUser(e.target.value)}
              placeholder={tr("Identifiant fictif de test (jamais transmis)", "Dummy test username (never transmitted)")}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
            />
            <input
              type="password"
              value={dummyPass}
              onChange={(e) => setDummyPass(e.target.value)}
              placeholder={tr("Mot de passe factice (jamais transmis)", "Dummy password (never transmitted)")}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-sm font-semibold"
            >
              {tr("Tester la soumission (voir le débriefing)", "Test submit (view debrief)")}
            </button>
          </form>
        ) : (
          <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 space-y-3">
            <div className="flex items-center gap-2 font-bold text-emerald-950 text-sm">
              <CheckCircle2 className="w-5 h-5 text-emerald-600" />
              {tr("Exercice terminé — Valeurs stockées :", "Exercise complete — Inputs stored:")} {debrief.inputs_stored}
            </div>
            <div className="text-xs font-semibold text-emerald-900">{tr("Ce qu'il fallait repérer :", "Clues to spot:")}</div>
            <ul className="list-disc list-inside text-xs text-emerald-900 space-y-1">
              {debrief.clues.map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
            <Link
              href="/tutor"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold"
            >
              <ShieldCheck className="w-4 h-4" /> {tr("Réviser la fiche Phishing dans le Tuteur", "Review Phishing lesson in Tutor")}
            </Link>
          </div>
        )}
      </Card>
    </div>
  );
}

export default function WrappedZeroCollectTrainingLandingPage() {
  return (
    <CWorkspaceShell>
      <ZeroCollectTrainingLandingPage />
    </CWorkspaceShell>
  );
}
