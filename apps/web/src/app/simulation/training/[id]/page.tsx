"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ShieldCheck, ArrowLeft, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card } from "@/components/ui";

export default function ZeroCollectTrainingLandingPage() {
  const params = useParams<{ id: string }>();
  const [dummyUser, setDummyUser] = useState("");
  const [dummyPass, setDummyPass] = useState("");
  const [debrief, setDebrief] = useState<{ inputs_stored: number; clues: string[] } | null>(null);

  const handleTrainingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    // HARD PRIVACY GUARANTEE (FR-P08 / C6): Clear inputs locally and NEVER send typed values in the request!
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
        <ArrowLeft className="w-4 h-4" /> Retour aux simulations
      </Link>

      <Card className="p-6 space-y-4 border-amber-200">
        <div className="flex items-center justify-between">
          <Badge variant="amber">[PRIVACYGUARD-SIMULATION]</Badge>
          <Badge variant="emerald">0 donnée collectée</Badge>
        </div>

        <h2 className="text-xl font-extrabold text-slate-900">
          Page d&apos;atterrissage pédagogique (Collecte nulle)
        </h2>
        <p className="text-xs text-slate-600">
          Cet écran simule une fausse page de connexion. Par conception, tout texte saisi ici est immédiatement détruit dans le navigateur et <strong>n&apos;est jamais envoyé ni stocké</strong>.
        </p>

        {!debrief ? (
          <form onSubmit={handleTrainingSubmit} className="space-y-3">
            <input
              type="text"
              value={dummyUser}
              onChange={(e) => setDummyUser(e.target.value)}
              placeholder="Identifiant fictif de test (jamais transmis)"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
            />
            <input
              type="password"
              value={dummyPass}
              onChange={(e) => setDummyPass(e.target.value)}
              placeholder="Mot de passe factice (jamais transmis)"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-sm font-semibold"
            >
              Tester la soumission (voir le débriefing)
            </button>
          </form>
        ) : (
          <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 space-y-3">
            <div className="flex items-center gap-2 font-bold text-emerald-950 text-sm">
              <CheckCircle2 className="w-5 h-5 text-emerald-600" />
              Exercice terminé — Valeurs stockées : {debrief.inputs_stored}
            </div>
            <div className="text-xs font-semibold text-emerald-900">Ce qu&apos;il fallait repérer :</div>
            <ul className="list-disc list-inside text-xs text-emerald-900 space-y-1">
              {debrief.clues.map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
            <Link
              href="/tutor"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold"
            >
              <ShieldCheck className="w-4 h-4" /> Réviser la fiche Phishing dans le Tuteur
            </Link>
          </div>
        )}
      </Card>
    </div>
  );
}
