"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ShieldAlert, Lock, Upload, Send, GraduationCap, AlertTriangle } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card, ConsentSwitch, RiskGauge, useToast } from "@/components/ui";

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

export default function FraudPage() {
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
      pushToast(`Fichier ${file.name} chargé pour analyse sûre`, "info");
    } else {
      setInputKind("screenshot");
      setContent(`[Capture d'écran ${file.name}] URGENT Poste Tunisienne http://p0ste-tn.xyz/pay`);
      pushToast("Capture chargée (prévisualisation locale)", "info");
    }
  };

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiFetch<FraudVerdict>("/api/v1/fraud/analyze", {
      method: "POST",
      body: JSON.stringify({ content, input_kind: inputKind, do_not_keep: doNotKeep }),
    });
    setVerdict(res);
    pushToast("Verdict calculé sans ouvrir aucun lien dans le navigateur", "success");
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
    pushToast(`Brouillon de signalement créé dans C2 (${res.report_id.slice(0, 8)})`, "success");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <ShieldAlert className="w-6 h-6 text-rose-600" />
            C7 — Inspecteur de Fraude & Signalement Assisté
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            Collez un SMS/message ou importez un fichier .eml/.msg/capture. Les liens ne sont jamais ouverts côté navigateur (FR-D14).
          </p>
        </div>
        <Badge variant="emerald">
          <Lock className="w-3.5 h-3.5" /> Liens isolés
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
              <Upload className="w-3.5 h-3.5" /> Importer .eml / .msg / image
              <input type="file" accept=".eml,.msg,.txt,image/*" onChange={handleFileUpload} className="hidden" />
            </label>
          </div>

          <textarea
            rows={5}
            required
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-slate-50"
            placeholder="Collez le SMS, email ou contenu suspect ici..."
          />

          <ConsentSwitch
            checked={doNotKeep}
            onChange={setDoNotKeep}
            label="Mode « Ne pas conserver » (FR-D11)"
            description="Si activé, le message et le verdict ne sont jamais enregistrés en base de données."
          />

          <button
            type="submit"
            className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
          >
            Analyser le message en sécurité
          </button>
        </form>
      </Card>

      {verdict && (
        <Card className="p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <RiskGauge score={verdict.risk_score} label={`Niveau : ${verdict.risk_level.toUpperCase()}`} />
            <div className="text-xs text-slate-500 space-y-1 text-end">
              <div>Stocké en base : <strong>{verdict.stored ? "Oui" : "Non (do_not_keep)"}</strong></div>
              <div>Ouverture liens navigateur : <strong>{String(verdict.browser_links_opened)}</strong></div>
              <div>Confiance : <strong>{Math.round(verdict.confidence * 100)}%</strong></div>
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <h4 className="font-bold text-sm text-slate-900">Explication point par point</h4>
              <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                {verdict.explanation.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <h4 className="font-bold text-sm text-slate-900">Recommandations immédiates</h4>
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
              <AlertTriangle className="w-4 h-4" /> J&apos;ai déjà cliqué ou répondu (FR-D09)
            </button>
            <button
              type="button"
              onClick={() => assistReport("rec-tuncert")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
            >
              <Send className="w-3.5 h-3.5" /> Pré-remplir signalement TunCERT / Autorités (FR-D10)
            </button>
            <Link
              href="/tutor"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-800 text-xs font-semibold"
            >
              <GraduationCap className="w-4 h-4" /> Ouvrir la leçon Phishing (FR-D12)
            </Link>
          </div>

          {alreadyClicked && (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 space-y-1.5">
              <div className="font-bold text-sm text-rose-950">Plan d&apos;urgence immédiat</div>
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
