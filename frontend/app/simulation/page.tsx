"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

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
import { useI18n } from "@/lib/i18n";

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

function SimulationPage() {
  const { tr } = useI18n();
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
    pushToast(tr("Préférences de simulation mises à jour", "Simulation preferences updated"), "success");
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
      pushToast(tr("Message de simulation délivré (marque fictive)", "Simulation message delivered (fictional brand)"), "success");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Simulation bloquée", "Simulation blocked"), "error");
    }
  };

  const recordEvent = async (id: string, event: "opened" | "clicked" | "reported") => {
    const res = await apiFetch<{ clues: string[] }>(`/api/v1/simulation/${id}/event`, {
      method: "POST",
      body: JSON.stringify({ event, reaction_delay_seconds: 12 }),
    });
    setDebrief(res.clues);
    pushToast(event === "reported" ? tr("Bravo ! Phishing signalé", "Great! Phishing reported") : tr("Événement enregistré", "Event recorded"), "info");
    await loadAll();
  };

  const stopAndPurge = async () => {
    await apiFetch("/api/v1/simulation/stop-and-purge", { method: "DELETE" });
    setDebrief(null);
    pushToast(tr("Simulation arrêtée et données supprimées immédiatement (FR-P14)", "Simulation stopped and data purged immediately (FR-P14)"), "success");
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <MailWarning className="w-6 h-6 text-indigo-600" />
            {tr("Simulation Phishing Éthique & Entraînement", "Ethical Phishing Simulation & Training")}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            {tr(
              "Consentement dédié, marques fictives, plafond 1/semaine, page d'atterrissage à collecte nulle et arrêt instantané.",
              "Dedicated consent, fictional brands, 1/week cap, zero-collection training landing page, and instant stop/purge."
            )}
          </p>
        </div>

        <button
          onClick={stopAndPurge}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shadow-sm"
        >
          <Trash2 className="w-4 h-4" /> {tr("Arrêt immédiat & suppression (FR-P14)", "Instant stop & purge (FR-P14)")}
        </button>
      </div>

      {settings && !settings.ethics_protocol_signed && (
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-2xl bg-amber-50 border border-amber-200 text-sm text-amber-950">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-5 h-5 text-amber-600 shrink-0" />
            <span>
              <strong>{tr("Pré-requis bloquant (FR-P15) :", "Blocking gate (FR-P15):")}</strong>{" "}
              {tr("Le protocole éthique doit être signé avant le premier envoi.", "The ethics protocol must be signed before the first run.")}
            </span>
          </div>
          <button
            type="button"
            onClick={async () => {
              await apiFetch("/api/v1/compliance/gates/G9/sign", {
                method: "POST",
                body: JSON.stringify({ signer_name: "Encadrant PFE / Supervisor", status: "signed" }),
              });
              pushToast(tr("Protocole éthique G9 signé", "Ethics protocol G9 signed"), "success");
              await loadAll();
            }}
            className="px-3.5 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
          >
            {tr("Signer le protocole éthique (G9)", "Sign ethics protocol (G9)")}
          </button>
        </div>
      )}

      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">{tr("Simulations reçues", "Simulations received")}</div>
            <div className="text-2xl font-extrabold mt-1">{stats.total}</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">{tr("Signalées correctement", "Correctly reported")}</div>
            <div className="text-2xl font-extrabold text-emerald-600 mt-1">{stats.reported}</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">{tr("Taux de détection", "Detection rate")}</div>
            <div className="text-2xl font-extrabold text-indigo-600 mt-1">{stats.detection_rate}%</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 font-semibold">{tr("Délai moyen", "Avg reaction")}</div>
            <div className="text-2xl font-extrabold mt-1">
              {stats.avg_reaction_seconds ? `${stats.avg_reaction_seconds}s` : "—"}
            </div>
          </Card>
        </div>
      )}

      {settings && (
        <Card className="p-6 space-y-4">
          <h3 className="font-bold text-lg text-slate-900">{tr("Contrôles de Consentement & Garde-fous", "Consent & Safeguard Controls")}</h3>
          <div className="grid md:grid-cols-2 gap-3">
            <ConsentSwitch
              checked={settings.consent_granted}
              onChange={(val) => updateSettings({ consent_granted: val })}
              label={tr("Consentement simulation phishing (FR-P01)", "Phishing simulation consent (FR-P01)")}
              description={tr("Révocable à tout moment. Réservé aux adultes vérifiés (18+).", "Revocable anytime. Restricted to verified adults (18+).")}
            />
            <ConsentSwitch
              checked={settings.paused}
              onChange={(val) => updateSettings({ paused: val })}
              label={tr("Mettre en pause les exercices (FR-P11)", "Pause exercises (FR-P11)")}
              description={tr("Suspend immédiatement toute nouvelle livraison.", "Immediately suspends new deliveries.")}
            />
          </div>

          <div>
            <div className="text-xs font-semibold text-slate-700 mb-2">
              {tr("Attributs exposés autorisés dans les scénarios (FR-P03) :", "Exposed attributes allowed in scenarios (FR-P03):")}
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
              <option value="urgent_delivery">ColisExpress Maghreb ({tr("Livraison", "Delivery")})</option>
              <option value="bank_mfa_reset">Banque Azur Méditerranée (MFA)</option>
              <option value="hr_policy_update">CloudDocs Atlas ({tr("RH", "HR")})</option>
              <option value="campus_scholarship">Portail Campus Horizon ({tr("Bourse", "Campus")})</option>
            </select>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(Number(e.target.value))}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
            >
              {[1, 2, 3, 4, 5].map((d) => (
                <option key={d} value={d}>{tr("Difficulté", "Difficulty")} {d}/5</option>
              ))}
            </select>
            <select
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
            >
              <option value="in_app">{tr("Boîte simulée in-app", "In-app simulated inbox")}</option>
              <option value="smtp">Email SMTP (MailHog / sandbox)</option>
            </select>
          </div>

          <button
            onClick={launchSim}
            className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
          >
            {tr("Lancer une simulation (max 1/semaine par défaut)", "Launch simulation (max 1/week default)")}
          </button>
        </Card>
      )}

      {debrief && (
        <Card className="p-5 bg-emerald-50 border-emerald-200 space-y-2">
          <div className="font-bold text-emerald-950 flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-emerald-600" />
            {tr("Débriefing immédiat — Indices à repérer", "Immediate debrief — Clues to spot")}
          </div>
          <ul className="list-disc list-inside text-xs text-emerald-900 space-y-1">
            {debrief.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </Card>
      )}

      <div className="space-y-3">
        <h3 className="font-bold text-lg text-slate-900">{tr("Boîte de réception simulée", "Simulated Inbox")}</h3>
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
                <Flag className="w-3.5 h-3.5" /> {tr("Signaler comme phishing", "Report as phishing")}
              </button>
              <Link
                href={`/simulation/training/${s.id}`}
                onClick={() => recordEvent(s.id, "clicked")}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-950 text-xs font-semibold"
              >
                {tr("Simuler un clic (page d'entraînement 0 collecte)", "Simulate click (0-collection training page)")} <ExternalLink className="w-3.5 h-3.5" />
              </Link>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

export default function WrappedSimulationPage() {
  return (
    <CWorkspaceShell>
      <SimulationPage />
    </CWorkspaceShell>
  );
}
