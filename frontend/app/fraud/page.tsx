"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useState } from "react";
import Link from "next/link";
import { ShieldAlert, Lock, Upload, Send, GraduationCap, AlertTriangle } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card, ConsentSwitch, RiskGauge, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

interface FraudVerdict {
  id: string;
  risk_score: number;
  risk_level: string;
  signals: Array<{ type: string; detail: string; points: number }>;
  explanation: string[];
  recommendations: string[];
  already_clicked_steps: string[];
  tutor_lesson_id: string;
  confidence: number;
  limits: string;
  stored: boolean;
  browser_links_opened: boolean;
}

const SAMPLE_SCAM =
  "URGENT Poste Tunisienne: Votre colis est bloqué. Payez 3,5 TND sous 24h et validez votre carte sur http://p0ste-tn-verif.xyz/login";

function FraudPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [content, setContent] = useState(SAMPLE_SCAM);
  const [inputKind, setInputKind] = useState<"text" | "eml" | "msg" | "screenshot">("text");
  const [doNotKeep, setDoNotKeep] = useState(true);
  const [verdict, setVerdict] = useState<FraudVerdict | null>(null);
  const [alreadyClicked, setAlreadyClicked] = useState(false);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.name.endsWith(".eml") || file.name.endsWith(".msg")) {
      setInputKind(file.name.endsWith(".msg") ? "msg" : "eml");
      const text = await file.text();
      setContent(text.slice(0, 15000));
      pushToast(tr(`Fichier ${file.name} chargé pour analyse sûre`, `File ${file.name} loaded for safe inspection`), "info");
    } else {
      setInputKind("screenshot");
      setContent(`[Capture d'écran ${file.name}] URGENT Poste Tunisienne http://p0ste-tn.xyz/pay`);
      pushToast(tr("Capture chargée (prévisualisation locale)", "Screenshot loaded (local preview)"), "info");
    }
  };

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiFetch<FraudVerdict>("/api/v1/fraud/analyze", {
      method: "POST",
      body: JSON.stringify({ content, input_kind: inputKind, do_not_keep: doNotKeep }),
    });
    setVerdict(res);
    pushToast(tr("Verdict calculé sans ouvrir aucun lien dans le navigateur", "Verdict computed without opening any link in browser"), "success");
  };

  const assistReport = async (recipientId: string) => {
    if (!verdict) return;
    const res = await apiFetch<{ report_id: string }>("/api/v1/fraud/assist-report", {
      method: "POST",
      body: JSON.stringify({
        verdict_id: verdict.id,
        recipient_id: recipientId,
        summary: verdict.explanation.join(" ; "),
      }),
    });
    pushToast(tr(`Brouillon de signalement créé (${res.report_id.slice(0, 8)})`, `Report draft created (${res.report_id.slice(0, 8)})`), "success");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <ShieldAlert className="w-6 h-6 text-rose-600" />
            {tr("Inspecteur de Fraude & Signalement Assisté", "Fraud Inspector & Assisted Reporting")}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            {tr(
              "Collez un SMS/message ou importez un fichier .eml/.msg/capture. Les liens ne sont jamais ouverts côté navigateur (FR-D14).",
              "Paste an SMS/message or upload a .eml/.msg/screenshot. Links are never opened in your browser (FR-D14)."
            )}
          </p>
        </div>
        <Badge variant="emerald">
          <Lock className="w-3.5 h-3.5" /> {tr("Liens isolés", "Isolated links")}
        </Badge>
      </div>

      <Card className="p-6 space-y-4">
        <form onSubmit={analyze} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              {(["text", "eml", "msg", "screenshot"] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setInputKind(k)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold uppercase border ${
                    inputKind === k
                      ? "bg-slate-900 text-white border-slate-900"
                      : "bg-white text-slate-600 border-slate-300"
                  }`}
                >
                  {k}
                </button>
              ))}
            </div>

            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-slate-50 hover:bg-slate-100 text-xs font-semibold cursor-pointer">
              <Upload className="w-3.5 h-3.5" /> {tr("Importer .eml / .msg / image", "Upload .eml / .msg / image")}
              <input type="file" accept=".eml,.msg,.txt,image/*" onChange={handleFileUpload} className="hidden" />
            </label>
          </div>

          <textarea
            rows={5}
            required
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-slate-50"
            placeholder={tr("Collez le SMS, email ou contenu suspect ici...", "Paste suspicious SMS, email or message here...")}
          />

          <ConsentSwitch
            checked={doNotKeep}
            onChange={setDoNotKeep}
            label={tr("Mode « Ne pas conserver » (FR-D11)", "'Do not keep' mode (FR-D11)")}
            description={tr("Si activé, le message et le verdict ne sont jamais enregistrés en base de données.", "When enabled, the message and verdict are never persisted to the database.")}
          />

          <button
            type="submit"
            className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
          >
            {tr("Analyser le message en sécurité", "Analyze message safely")}
          </button>
        </form>
      </Card>

      {verdict && (
        <Card className="p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <RiskGauge score={verdict.risk_score} label={`${tr("Niveau", "Level")}: ${verdict.risk_level.toUpperCase()}`} />
            <div className="text-xs text-slate-500 space-y-1 text-end">
              <div>{tr("Stocké en base", "Stored in DB")}: <strong>{verdict.stored ? tr("Oui", "Yes") : tr("Non (do_not_keep)", "No (do_not_keep)")}</strong></div>
              <div>{tr("Ouverture liens navigateur", "Browser links opened")}: <strong>{String(verdict.browser_links_opened)}</strong></div>
              <div>{tr("Confiance", "Confidence")}: <strong>{Math.round(verdict.confidence * 100)}%</strong></div>
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <h4 className="font-bold text-sm text-slate-900">{tr("Explication point par point", "Point-by-point explanation")}</h4>
              <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                {verdict.explanation.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <h4 className="font-bold text-sm text-slate-900">{tr("Recommandations immédiates", "Immediate recommendations")}</h4>
              <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                {verdict.recommendations.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setAlreadyClicked(!alreadyClicked)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-950 text-xs font-semibold"
            >
              <AlertTriangle className="w-4 h-4" /> {tr("J'ai déjà cliqué ou répondu (FR-D09)", "I already clicked or replied (FR-D09)")}
            </button>
            <button
              type="button"
              onClick={() => assistReport("rec-tuncert")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
            >
              <Send className="w-3.5 h-3.5" /> {tr("Pré-remplir signalement TunCERT / Autorités (FR-D10)", "Pre-fill report to CERT / Authorities (FR-D10)")}
            </button>
            <Link
              href="/tutor"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-800 text-xs font-semibold"
            >
              <GraduationCap className="w-4 h-4" /> {tr("Ouvrir la leçon Phishing (FR-D12)", "Open Phishing lesson (FR-D12)")}
            </Link>
          </div>

          {alreadyClicked && (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 space-y-1.5">
              <div className="font-bold text-sm text-rose-950">{tr("Plan d'urgence immédiat", "Immediate emergency plan")}</div>
              {verdict.already_clicked_steps.map((s, i) => (
                <p key={i} className="text-xs text-rose-900">{s}</p>
              ))}
            </div>
          )}

          <p className="text-[11px] text-slate-400">{verdict.limits}</p>
        </Card>
      )}
    </div>
  );
}

export default function WrappedFraudPage() {
  return (
    <CWorkspaceShell>
      <FraudPage />
    </CWorkspaceShell>
  );
}
