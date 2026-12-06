"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import {
  ClipboardCheck,
  AlertTriangle,
  Sparkles,
  Download,
  ShieldCheck,
  Globe,
  Code,
  Link2,
} from "lucide-react";
import { apiFetch, FormAnalysisResult } from "@/lib/api-client";
import { Badge, Card, RiskGauge, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

interface HistoryItem {
  id: string;
  domain: string;
  purpose: string;
  input_mode: string;
  risk_score: number;
  field_count: number;
  unnecessary_count: number;
  analysis_duration_ms: number;
  created_at: string;
}

const SAMPLE_HTML = `<form action="/subscribe" method="post">
  <label for="email">Adresse Email</label>
  <input id="email" name="email" type="email" required />
  <label for="cin">Numéro CIN</label>
  <input id="cin" name="cin" type="text" required />
  <label for="phone">Téléphone</label>
  <input id="phone" name="phone" type="tel" />
  <label><input type="checkbox" name="promo" checked /> Recevoir les offres de nos partenaires marketing</label>
  <a href="/privacy-policy">Politique de confidentialité</a>
</form>`;

function FormsPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [inputTab, setInputTab] = useState<"html" | "url">("html");
  const [purpose, setPurpose] = useState("newsletter");
  const [url, setUrl] = useState("");
  const [html, setHtml] = useState(SAMPLE_HTML);
  const [result, setResult] = useState<FormAnalysisResult | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [alias, setAlias] = useState<{ email_plus_alias: string; relay_alias: string; handle_alias: string } | null>(null);
  const [loading, setLoading] = useState(false);

  const loadHistory = async () => {
    try {
      const h = await apiFetch<HistoryItem[]>("/api/v1/forms/history");
      setHistory(h);
    } catch {
      // ignore unauthenticated
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiFetch<FormAnalysisResult>("/api/v1/forms/analyze", {
        method: "POST",
        body: JSON.stringify({
          purpose,
          url: inputTab === "url" ? url : "",
          html: inputTab === "html" ? html : "",
        }),
      });
      setResult(res);
      pushToast(
        tr(`Analyse terminée en ${res.analysis_duration_ms} ms (0 saisie stockée)`, `Analysis completed in ${res.analysis_duration_ms} ms (0 inputs stored)`),
        "success"
      );
      await loadHistory();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur d'analyse", "Analysis failed"), "error");
    } finally {
      setLoading(false);
    }
  };

  const generateAlias = async () => {
    const res = await apiFetch<{ email_plus_alias: string; relay_alias: string; handle_alias: string }>(
      "/api/v1/forms/aliases/generate",
      {
        method: "POST",
        body: JSON.stringify({ base_email: "amine.benali@example.tn", service_domain: result?.domain || "service.tn" }),
      }
    );
    setAlias(res);
    pushToast(tr("Alias de protection générés (FR-F12)", "Privacy aliases generated (FR-F12)"), "info");
  };

  const downloadCsv = async () => {
    const csv = await apiFetch<string>("/api/v1/forms/history/export.csv");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "privacyguard-forms-history.csv";
    a.click();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <ClipboardCheck className="w-6 h-6 text-indigo-600" />
            {tr("Analyseur de Formulaires & Dark Patterns", "Form Analyzer & Dark Patterns")}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            {tr(
              "Évalue la minimisation, la politique de confidentialité et les pièges d'interface — sans jamais transmettre de valeur saisie (FR-F10).",
              "Assesses data minimization, privacy policies, and UI dark patterns — without ever transmitting typed values (FR-F10)."
            )}
          </p>
        </div>
        <Badge variant="emerald">
          <ShieldCheck className="w-3.5 h-3.5" /> {tr("Zéro valeur saisie collectée", "Zero typed values collected")}
        </Badge>
      </div>

      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex gap-2 bg-slate-100 p-1 rounded-xl">
            <button
              type="button"
              onClick={() => setInputTab("html")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                inputTab === "html" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              <Code className="w-3.5 h-3.5" /> {tr("HTML collé", "Pasted HTML")}
            </button>
            <button
              type="button"
              onClick={() => setInputTab("url")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                inputTab === "url" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              <Globe className="w-3.5 h-3.5" /> {tr("URL (rendu serveur)", "URL (server render)")}
            </button>
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="purpose-select" className="text-xs font-semibold text-slate-600">
              {tr("Finalité :", "Purpose:")}
            </label>
            <select
              id="purpose-select"
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-medium"
            >
              <option value="newsletter">Newsletter</option>
              <option value="account_signup">{tr("Création de compte", "Account signup")}</option>
              <option value="contact">{tr("Contact", "Contact form")}</option>
              <option value="ecommerce_checkout">{tr("Commande / Paiement", "Checkout / Delivery")}</option>
            </select>
          </div>
        </div>

        <form onSubmit={analyze} className="space-y-4">
          {inputTab === "url" ? (
            <input
              type="url"
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://site-exemple.tn/inscription"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm"
            />
          ) : (
            <textarea
              rows={6}
              required
              value={html}
              onChange={(e) => setHtml(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-xs font-mono bg-slate-50"
            />
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={loading}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold disabled:opacity-50"
            >
              {loading ? tr("Analyse...", "Analyzing...") : tr("Analyser la structure (< 20s)", "Analyze structure (< 20s)")}
            </button>
            <button
              type="button"
              onClick={generateAlias}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold"
            >
              <Sparkles className="w-4 h-4 text-indigo-600" /> {tr("Générer un alias (FR-F12)", "Generate alias (FR-F12)")}
            </button>
          </div>
        </form>

        {alias && (
          <div className="p-4 rounded-xl bg-indigo-50 border border-indigo-200 text-xs space-y-1">
            <div className="font-bold text-indigo-950">{tr("Alias recommandés pour cloisonner ce formulaire :", "Recommended aliases to isolate this form:")}</div>
            <div>{tr("Email +tag", "Email +tag")}: <code className="bg-white px-1.5 py-0.5 rounded">{alias.email_plus_alias}</code></div>
            <div>{tr("Relais", "Relay")}: <code className="bg-white px-1.5 py-0.5 rounded">{alias.relay_alias}</code></div>
            <div>{tr("Pseudonyme", "Handle")}: <code className="bg-white px-1.5 py-0.5 rounded">{alias.handle_alias}</code></div>
          </div>
        )}
      </Card>

      {result && (
        <div className="space-y-4">
          <div className="grid md:grid-cols-3 gap-4">
            <Card className="p-5">
              <RiskGauge score={result.risk_score} label={tr("Risque formulaire", "Form risk")} />
              <div className="text-[11px] text-slate-500 mt-3">
                {tr("Temps d'analyse", "Duration")}: {result.analysis_duration_ms} ms • {tr("Valeurs stockées", "Stored values")}: {String(result.typed_values_stored)}
              </div>
            </Card>

            <Card className="p-5 space-y-2">
              <div className="text-xs font-bold uppercase text-slate-500">{tr("Contrôles Techniques (FR-F05/F06)", "Technical Checks (FR-F05/F06)")}</div>
              <div className="text-xs space-y-1">
                <div>HTTPS : <strong>{result.technical_checks.https ? tr("Oui", "Yes") : tr("Non (Danger)", "No (Risk)")}</strong></div>
                <div>{tr("Risque typosquatting", "Typosquatting risk")}: <strong>{result.technical_checks.typosquat_risk ? tr("Détecté", "Detected") : tr("Aucun", "None")}</strong></div>
                <div>{tr("Scripts tiers", "Third-party scripts")}: <strong>{result.technical_checks.third_party_scripts.length}</strong></div>
                <div className="flex items-start gap-1 text-slate-600 pt-1">
                  <Link2 className="w-3.5 h-3.5 shrink-0 mt-0.5 text-indigo-600" />
                  <span>{result.policy_summary.summary}</span>
                </div>
              </div>
            </Card>

            <Card className="p-5 space-y-2">
              <div className="text-xs font-bold uppercase text-slate-500">{tr("Recommandations", "Recommendations")}</div>
              <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                {result.recommendations.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </Card>
          </div>

          {result.dark_patterns.length > 0 && (
            <Card className="p-4 bg-amber-50/80 border-amber-200 space-y-1">
              <div className="font-bold text-sm text-amber-950 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600" /> {tr("Dark patterns détectés (FR-F07)", "Dark patterns detected (FR-F07)")}
              </div>
              {result.dark_patterns.map((dp, i) => (
                <p key={i} className="text-xs text-amber-900">• {dp.detail}</p>
              ))}
            </Card>
          )}

          {result.exposure_correlation.length > 0 && (
            <Card className="p-4 bg-rose-50/70 border-rose-200 space-y-1">
              <div className="font-bold text-sm text-rose-950">{tr("Corrélation avec vos expositions connues (FR-F11)", "Correlation with known exposures (FR-F11)")}</div>
              {result.exposure_correlation.map((c, i) => (
                <p key={i} className="text-xs text-rose-900">• {c.note}</p>
              ))}
            </Card>
          )}

          <Card className="p-5">
            <h3 className="font-bold text-sm text-slate-900 mb-3">{tr("Analyse champ par champ", "Field-by-field analysis")} ({result.field_count})</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-start">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="p-2.5">{tr("Champ", "Field")}</th>
                    <th className="p-2.5">{tr("Type", "Type")}</th>
                    <th className="p-2.5">{tr("Sensibilité", "Sensitivity")}</th>
                    <th className="p-2.5">{tr("Nécessité", "Necessity")}</th>
                    <th className="p-2.5">{tr("Justification", "Justification")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.fields.map((f, idx) => (
                    <tr key={idx}>
                      <td className="p-2.5 font-semibold">{f.label || f.name}</td>
                      <td className="p-2.5 font-mono">{f.type}</td>
                      <td className="p-2.5">
                        <Badge variant={f.sensitivity === "critical" ? "rose" : f.sensitivity === "high" ? "amber" : "slate"}>
                          {f.sensitivity}
                        </Badge>
                      </td>
                      <td className="p-2.5">
                        <Badge variant={f.necessary ? "emerald" : "rose"}>
                          {f.necessary ? tr("Nécessaire", "Necessary") : tr("Excessif", "Excessive")}
                        </Badge>
                      </td>
                      <td className="p-2.5 text-slate-600">{f.justification}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {history.length > 0 && (
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-sm text-slate-900">{tr("Historique des audits (FR-F13)", "Audit history (FR-F13)")}</h3>
            <button
              onClick={downloadCsv}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-semibold hover:bg-slate-50"
            >
              <Download className="w-3.5 h-3.5" /> {tr("Export CSV", "Export CSV")}
            </button>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
            {history.slice(0, 6).map((h) => (
              <div key={h.id} className="p-3 rounded-xl border border-slate-200 bg-slate-50 flex justify-between items-center">
                <div>
                  <div className="font-semibold">{h.domain || tr("HTML collé", "Pasted HTML")}</div>
                  <div className="text-slate-500">{h.purpose} • {h.field_count} {tr("champs", "fields")}</div>
                </div>
                <Badge variant={h.risk_score >= 50 ? "rose" : "emerald"}>{h.risk_score}/100</Badge>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

export default function WrappedFormsPage() {
  return (
    <CWorkspaceShell>
      <FormsPage />
    </CWorkspaceShell>
  );
}
