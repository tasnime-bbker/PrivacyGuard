"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useMemo, useState } from "react";
import {
  ClipboardCheck,
  AlertTriangle,
  ShieldCheck,
  Globe,
  Code,
  CheckCircle2,
} from "lucide-react";
import { apiFetch, FormAnalysisResult } from "@/lib/api-client";
import { Badge, Card, RiskGauge, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

const PRESETS: Record<string, { labelFr: string; labelEn: string; purpose: string; html: string }> = {
  abusive_newsletter: {
    labelFr: "Newsletter intrusive",
    labelEn: "Intrusive newsletter",
    purpose: "newsletter",
    html: `<form action="/subscribe" method="post">
  <label for="email">Adresse Email</label>
  <input id="email" name="email" type="email" required />
  <label for="cin">Numéro CIN</label>
  <input id="cin" name="cin" type="text" required />
  <label for="phone">Téléphone</label>
  <input id="phone" name="phone" type="tel" />
  <label><input type="checkbox" name="promo" checked /> Recevoir les offres de nos partenaires marketing</label>
  <a href="/privacy-policy">Politique de confidentialité</a>
</form>`,
  },
  clean_signup: {
    labelFr: "Inscription sobre",
    labelEn: "Minimal signup",
    purpose: "account_signup",
    html: `<form action="https://service.example.tn/register" method="post">
  <label for="name">Nom d'usage</label>
  <input id="name" name="name" type="text" required />
  <label for="email">Email</label>
  <input id="email" name="email" type="email" required />
  <label for="password">Mot de passe</label>
  <input id="password" name="password" type="password" required />
  <a href="/confidentialite">Politique de confidentialité</a>
</form>`,
  },
  tricky_checkout: {
    labelFr: "Commande piégée",
    labelEn: "Tricky checkout",
    purpose: "ecommerce_checkout",
    html: `<form action="http://shop-promo.example/pay" method="post">
  <label for="name">Nom complet</label>
  <input id="name" name="name" type="text" required />
  <label for="email">Email</label>
  <input id="email" name="email" type="email" required />
  <label for="address">Adresse de livraison</label>
  <input id="address" name="address" type="text" required />
  <label for="birth">Date de naissance</label>
  <input id="birth" name="birth" type="date" />
  <label><input type="checkbox" name="partners" checked required /> En continuant vous acceptez tous nos partenaires commerciaux</label>
</form>`,
  },
};

function FormsPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [inputTab, setInputTab] = useState<"html" | "url">("html");
  const [purpose, setPurpose] = useState("newsletter");
  const [customPurpose, setCustomPurpose] = useState("");
  const [url, setUrl] = useState("");
  const [html, setHtml] = useState(PRESETS.abusive_newsletter.html);
  const [result, setResult] = useState<FormAnalysisResult | null>(null);
  const [onlyExcessive, setOnlyExcessive] = useState(false);
  const [loading, setLoading] = useState(false);

  const applyPreset = (key: string) => {
    const p = PRESETS[key];
    if (!p) return;
    setInputTab("html");
    setPurpose(p.purpose);
    setHtml(p.html);
  };

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    const resolvedPurpose = purpose === "custom" ? customPurpose.trim() || tr("Formulaire personnalisé", "Custom form") : purpose;
    setLoading(true);
    try {
      const res = await apiFetch<FormAnalysisResult>("/api/v1/forms/analyze", {
        method: "POST",
        body: JSON.stringify({
          purpose: resolvedPurpose,
          url: inputTab === "url" ? url : "",
          html: inputTab === "html" ? html : "",
        }),
      });
      setResult(res);
      setOnlyExcessive(false);
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur d'analyse", "Analysis failed"), "error");
    } finally {
      setLoading(false);
    }
  };

  const displayedFields = useMemo(() => {
    if (!result?.fields) return [];
    return onlyExcessive ? result.fields.filter((f) => !f.necessary) : result.fields;
  }, [result, onlyExcessive]);

  const activeAlerts = useMemo(() => {
    if (!result) return [];
    const alerts: string[] = [];
    if (!result.technical_checks.https) {
      alerts.push(tr("Page HTTP non chiffrée : ne saisissez aucune donnée sensible.", "Insecure HTTP page: do not enter sensitive data."));
    }
    if (result.technical_checks.typosquat_risk) {
      alerts.push(tr("Nom de domaine suspect (possible usurpation).", "Suspicious domain name (possible typosquatting)."));
    }
    if (!result.policy_summary.found) {
      alerts.push(tr("Aucune politique de confidentialité détectée.", "No privacy policy link found."));
    }
    if (result.technical_checks.third_party_scripts.length > 0) {
      alerts.push(
        tr(
          `${result.technical_checks.third_party_scripts.length} script(s) tiers externe(s) détecté(s).`,
          `${result.technical_checks.third_party_scripts.length} external third-party script(s) detected.`
        )
      );
    }
    return alerts;
  }, [result, tr]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="landing-kicker">{tr("INSPECTEUR FRAUDE / FORMULAIRES RGPD", "FRAUD INSPECTOR / GDPR FORMS")}</p>
          <h1 className="check-title flex items-center gap-2.5">
            <ClipboardCheck className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
            {tr("Analyseur de Formulaires & Dark Patterns", "Form Analyzer & Dark Patterns")}
          </h1>
          <p className="check-intro !mb-0">
            {tr(
              "Repérez rapidement les champs excessifs et les pièges avant de valider un formulaire.",
              "Quickly spot excessive fields and UI traps before submitting a form."
            )}
          </p>
        </div>
        <Badge variant="emerald">
          <ShieldCheck className="w-3.5 h-3.5" /> {tr("Aucune valeur saisie collectée", "Zero typed values collected")}
        </Badge>
      </div>

      {/* Input Card */}
      <Card className="p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex gap-1.5 bg-slate-100 p-1 rounded-xl">
            <button
              type="button"
              onClick={() => setInputTab("html")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                inputTab === "html" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              <Code className="w-3.5 h-3.5" /> {tr("HTML du formulaire", "Form HTML")}
            </button>
            <button
              type="button"
              onClick={() => setInputTab("url")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                inputTab === "url" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              <Globe className="w-3.5 h-3.5" /> {tr("URL d'une page", "Page URL")}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="purpose-select" className="text-xs font-semibold text-slate-600">
              {tr("Objectif :", "Purpose:")}
            </label>
            <select
              id="purpose-select"
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-semibold bg-white"
            >
              <option value="newsletter">{tr("Newsletter", "Newsletter")}</option>
              <option value="account_signup">{tr("Création de compte", "Account signup")}</option>
              <option value="login">{tr("Connexion", "Login")}</option>
              <option value="contact">{tr("Formulaire de contact", "Contact form")}</option>
              <option value="ecommerce_checkout">{tr("Commande / Livraison", "Checkout / Delivery")}</option>
              <option value="custom">{tr("Autre objectif (préciser...)", "Other purpose (specify...)")}</option>
            </select>
          </div>
        </div>

        {purpose === "custom" && (
          <div>
            <label htmlFor="custom-purpose" className="block text-xs font-semibold text-slate-700 mb-1">
              {tr("Précisez le contexte du formulaire (utilisé par l'IA pour évaluer chaque champ) :", "Specify the form context (used by AI to evaluate each field):")}
            </label>
            <input
              id="custom-purpose"
              type="text"
              required
              value={customPurpose}
              onChange={(e) => setCustomPurpose(e.target.value)}
              placeholder={tr("Ex : Candidature de stage, Téléchargement livre blanc PDF, Prise de RDV médical...", "E.g.: Internship application, Whitepaper download, Doctor booking...")}
              className="w-full px-3.5 py-2 rounded-xl border border-indigo-300 bg-indigo-50/30 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        )}

        <form onSubmit={analyze} className="space-y-3">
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
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-slate-500">{tr("Exemples :", "Examples:")}</span>
                {Object.entries(PRESETS).map(([k, p]) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => applyPreset(k)}
                    className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-700 font-medium cursor-pointer transition-colors"
                  >
                    {tr(p.labelFr, p.labelEn)}
                  </button>
                ))}
              </div>
              <textarea
                rows={5}
                required
                value={html}
                onChange={(e) => setHtml(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-xs font-mono bg-slate-50"
              />
            </div>
          )}

          <div className="pt-1">
            <button
              type="submit"
              disabled={loading}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold disabled:opacity-50 cursor-pointer shadow-sm"
            >
              {loading ? tr("Analyse en cours...", "Analyzing...") : tr("Analyser le formulaire", "Analyze form")}
            </button>
          </div>
        </form>
      </Card>

      {/* Essential-Only Result Section */}
      {result && (
        <div className="space-y-4">
          {/* 1. Verdict + Key Actions + Real Alerts Only */}
          <Card className="p-6 space-y-5">
            <div className="flex flex-col md:flex-row md:items-center gap-6">
              <RiskGauge score={result.risk_score} label={tr("Score de risque", "Risk score")} />
              <div className="space-y-2 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-lg font-extrabold text-slate-900">
                    {result.verdict?.title || tr("Résultat de l'analyse", "Analysis verdict")}
                  </h3>
                  {result.analysis_engine?.startsWith("hybrid_ai") && (
                    <Badge variant="indigo">{tr("Analyse Hybride IA", "Hybrid AI")}</Badge>
                  )}
                </div>
                <ul className="space-y-1.5 text-sm text-slate-700">
                  {result.recommendations.map((rec, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <CheckCircle2 className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                      <span>{rec}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {(result.dark_patterns.length > 0 || activeAlerts.length > 0) && (
              <div className="pt-4 border-t border-slate-100 space-y-2">
                {result.dark_patterns.map((dp, i) => (
                  <div key={`dp-${i}`} className="flex items-start gap-2 text-xs text-amber-950 bg-amber-50 border border-amber-200 rounded-xl px-3.5 py-2.5">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <span>{dp.detail}</span>
                  </div>
                ))}
                {activeAlerts.map((al, i) => (
                  <div key={`al-${i}`} className="flex items-start gap-2 text-xs text-rose-950 bg-rose-50 border border-rose-200 rounded-xl px-3.5 py-2.5">
                    <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                    <span>{al}</span>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* 2. Clean 3-Column Fields Verdict Table */}
          {result.fields.length > 0 && (
            <Card className="p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="font-bold text-sm text-slate-900">
                  {tr("Champs du formulaire", "Form fields")} ({result.field_count})
                </h4>
                {result.unnecessary_count > 0 && (
                  <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={onlyExcessive}
                      onChange={(e) => setOnlyExcessive(e.target.checked)}
                    />
                    {tr("Uniquement les champs excessifs", "Excessive fields only")} ({result.unnecessary_count})
                  </label>
                )}
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs text-start">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="p-2.5">{tr("Champ", "Field")}</th>
                      <th className="p-2.5">{tr("Verdict", "Verdict")}</th>
                      <th className="p-2.5">{tr("Pourquoi", "Reason")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {displayedFields.map((f, idx) => (
                      <tr key={idx} className={!f.necessary ? "bg-rose-50/40" : ""}>
                        <td className="p-2.5 font-semibold text-slate-900">{f.label || f.name}</td>
                        <td className="p-2.5">
                          <Badge variant={f.necessary ? "emerald" : "rose"}>
                            {f.necessary ? tr("Essentiel", "Essential") : tr("Excessif", "Excessive")}
                          </Badge>
                        </td>
                        <td className="p-2.5 text-slate-700">{f.justification}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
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
