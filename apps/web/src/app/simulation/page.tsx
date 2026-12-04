"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  MailWarning,
  Flag,
  Trash2,
  CheckCircle2,
  ExternalLink,
  AlertCircle,
  PauseCircle,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card, ConsentSwitch, useToast } from "@/components/ui";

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

export default function SimulationPage() {
  const { pushToast } = useToast();
  const [settings, setSettings] = useState<SimSettings | null>(null);
  const [inbox, setInbox] = useState<SimMessage[]>([]);
  const [stats, setStats] = useState<SimStats | null>(null);
  const [scenario, setScenario] = useState("urgent_delivery");
  const [difficulty, setDifficulty] = useState(2);
  const [channel, setChannel] = useState("in_app");
  const [debrief, setDebrief] = useState<string[] | null>(null);

  const loadAll = async () => {
    try {
      const [st, box] = await Promise.all([
        apiFetch<SimSettings>("/api/v1/simulation/settings"),
        apiFetch<{ messages: SimMessage[]; stats: SimStats }>("/api/v1/simulation/inbox"),
      ]);
      setSettings(st);
      setInbox(box.messages);
      setStats(box.stats);
    } catch {
      // unauthenticated
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const updateSettings = async (patch: Partial<SimSettings>) => {
    if (!settings) return;
    const next = { ...settings, ...patch };
    await apiFetch("/api/v1/simulation/settings", {
      method: "POST",
      body: JSON.stringify({
        consent_granted: next.consent_granted,
        paused: next.paused,
        allowed_attributes: next.allowed_attributes,
        preferred_channel: next.preferred_channel,
        window_start_hour: next.window_start_hour,
        window_end_hour: next.window_end_hour,
      }),
    });
    setSettings(next);
    pushToast("Préférences de simulation mises à jour", "success");
  };

  const toggleAttr = (attr: string) => {
    if (!settings) return;
    const cur = settings.allowed_attributes;
    const next = cur.includes(attr) ? cur.filter((x) => x !== attr) : [...cur, attr];
    updateSettings({ allowed_attributes: next });
  };

  const launchSim = async () => {
    try {
      await apiFetch("/api/v1/simulation/launch", {
        method: "POST",
        body: JSON.stringify({
          scenario_type: scenario,
          difficulty,
          channel,
          allowed_attribute_types: settings?.allowed_attributes || ["full_name", "city"],
        }),
      });
      pushToast("Message de simulation délivré (marque fictive)", "success");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Simulation bloquée", "error");
    }
  };

  const recordEvent = async (id: string, event: "opened" | "clicked" | "reported") => {
    const res = await apiFetch<{ clues: string[] }>(`/api/v1/simulation/${id}/event`, {
      method: "POST",
      body: JSON.stringify({ event, reaction_delay_seconds: 12 }),
    });
    setDebrief(res.clues);
    pushToast(event === "reported" ? "Bravo ! Phishing signalé" : "Événement enregistré", "info");
    await loadAll();
  };

  const stopAndPurge = async () => {
    await apiFetch("/api/v1/simulation/stop-and-purge", { method: "DELETE" });
    setDebrief(null);
    pushToast("Simulation arrêtée et données supprimées immédiatement (FR-P14)", "success");
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <MailWarning className="w-6 h-6 text-indigo-600" />
            C6 — Simulation Phishing Éthique & Expérience Utilisateur
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            Consentement dédié, marques fictives, plafond 1/semaine, page d&apos;atterrissage à collecte nulle et arrêt instantané.
          </p>
        </div>

        <button
          onClick={stopAndPurge}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shadow-sm"
        >
          <Trash2 className="w-4 h-4" /> Arrêt immédiat & suppression (FR-P14)
        </button>
      </div>

      {settings && !settings.ethics_protocol_signed && (
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-2xl bg-amber-50 border border-amber-200 text-sm text-amber-950">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-5 h-5 text-amber-600 shrink-0" />
            <span>
              <strong>Pré-requis bloquant (FR-P15) :</strong> Le protocole éthique (Gate G9) doit être signé dans Conformité (C8) avant le premier envoi.
            </span>
          </div>
          <Link href="/compliance" className="px-3.5 py-1.5 rounded-xl bg-amber-600 text-white text-xs font-semibold">
            Ouvrir Conformité (C8)
          </Link>
        </div>
      )}

      {/* Progress Dashboard (FR-P13) */}
      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">Simulations reçues</div>
            <div className="text-2xl font-extrabold mt-1">{stats.total}</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">Signalées correctement</div>
            <div className="text-2xl font-extrabold text-emerald-600 mt-1">{stats.reported}</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">Taux de détection</div>
            <div className="text-2xl font-extrabold text-indigo-600 mt-1">{stats.detection_rate}%</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">Délai moyen</div>
            <div className="text-2xl font-extrabold mt-1">
              {stats.avg_reaction_seconds ? `${stats.avg_reaction_seconds}s` : "—"}
            </div>
          </Card>
        </div>
      )}

      {/* Consent, Pause & Attribute Selection */}
      {settings && (
        <Card className="p-6 space-y-4">
          <h3 className="font-bold text-lg text-slate-900">Contrôles de Consentement & Garde-fous</h3>
          <div className="grid md:grid-cols-2 gap-3">
            <ConsentSwitch
              checked={settings.consent_granted}
              onChange={(val) => updateSettings({ consent_granted: val })}
              label="Consentement simulation phishing (FR-P01)"
              description="Révocable à tout moment. Réservé aux adultes vérifiés (18+)."
            />
            <ConsentSwitch
              checked={settings.paused}
              onChange={(val) => updateSettings({ paused: val })}
              label="Mettre en pause les exercices (FR-P11)"
              description="Suspend immédiatement toute nouvelle livraison."
            />
          </div>

          <div>
            <div className="text-xs font-semibold text-slate-700 mb-2">
              Attributs exposés autorisés dans les scénarios (FR-P03) :
            </div>
            <div className="flex flex-wrap gap-2">
              {["full_name", "email", "phone", "city", "employer", "school"].map((attr) => {
                const active = settings.allowed_attributes.includes(attr);
                return (
                  <button
                    key={attr}
                    type="button"
                    onClick={() => toggleAttr(attr)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition-colors ${
                      active
                        ? "bg-indigo-600 text-white border-indigo-600"
                        : "bg-white text-slate-600 border-slate-300"
                    }`}
                  >
                    {active ? "✓ " : ""}{attr}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid sm:grid-cols-3 gap-3 pt-2 border-t border-slate-100">
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
            >
              <option value="urgent_delivery">ColisExpress Maghreb (Livraison)</option>
              <option value="bank_mfa_reset">Banque Azur Méditerranée (MFA)</option>
              <option value="hr_policy_update">CloudDocs Atlas (RH)</option>
              <option value="campus_scholarship">Portail Campus Horizon (Bourse)</option>
            </select>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(Number(e.target.value))}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
            >
              {[1, 2, 3, 4, 5].map((d) => (
                <option key={d} value={d}>Difficulté {d}/5</option>
              ))}
            </select>
            <select
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
            >
              <option value="in_app">Boîte simulée in-app</option>
              <option value="smtp">Email SMTP (MailHog / sandbox)</option>
            </select>
          </div>

          <button
            onClick={launchSim}
            className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
          >
            Lancer une simulation (max 1/semaine par défaut)
          </button>
        </Card>
      )}

      {debrief && (
        <Card className="p-5 bg-emerald-50 border-emerald-200 space-y-2">
          <div className="font-bold text-emerald-950 flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-emerald-600" />
            Débriefing immédiat — Indices à repérer
          </div>
          <ul className="list-disc list-inside text-xs text-emerald-900 space-y-1">
            {debrief.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </Card>
      )}

      {/* Simulated Inbox */}
      <div className="space-y-3">
        <h3 className="font-bold text-lg text-slate-900">Boîte de réception simulée</h3>
        {inbox.map((s) => (
          <Card key={s.id} className="p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold text-slate-900">
                <PauseCircle className="w-4 h-4 text-amber-600" />
                <span>{s.subject}</span>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="indigo">{s.fictional_brand}</Badge>
                <Badge variant={s.status === "reported" ? "emerald" : "amber"}>{s.status}</Badge>
              </div>
            </div>
            <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-3.5 rounded-xl border border-slate-200 font-sans">
              {s.body_text}
            </pre>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => recordEvent(s.id, "reported")}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
              >
                <Flag className="w-3.5 h-3.5" /> Signaler comme phishing
              </button>
              <Link
                href={`/simulation/training/${s.id}`}
                onClick={() => recordEvent(s.id, "clicked")}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-950 text-xs font-semibold"
              >
                Simuler un clic (page d&apos;entraînement 0 collecte) <ExternalLink className="w-3.5 h-3.5" />
              </Link>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
