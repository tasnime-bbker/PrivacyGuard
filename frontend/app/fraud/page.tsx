"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ShieldAlert,
  ShieldCheck,
  Lock,
  Upload,
  Send,
  GraduationCap,
  AlertTriangle,
  Link2Off,
  MailCheck,
  Phone,
  Sparkles,
  FileWarning,
  ArrowRight,
  Image as ImageIcon,
  Crosshair,
  ClipboardCheck,
} from "lucide-react";
import { apiFetch, type FormAnalysisResult } from "@/lib/api-client";
import { Badge, Card, ConsentSwitch, RiskGauge, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

type FraudChannelKind = "text" | "sms" | "eml" | "msg" | "messaging" | "url" | "screenshot" | "form";
type EmergencyScenarioKey = "clicked_link" | "entered_credentials" | "shared_otp_or_card" | "opened_attachment";

interface ExtractedUrlItem {
  defanged: string;
  original_host: string;
  scheme: string;
  risk_level: string;
  flags: string[];
}

interface EmailForensicsInfo {
  has_headers: boolean;
  subject_header?: string;
  from_header: string;
  from_display: string;
  from_email: string;
  from_domain: string;
  display_name_spoofing: boolean;
  reply_to: string;
  reply_to_mismatch: boolean;
  return_path: string;
  return_path_mismatch: boolean;
  spf: string;
  dkim: string;
  dmarc: string;
  mismatched_anchors: string[];
  dangerous_attachments: string[];
}

interface SuspiciousPart {
  zone: string;
  zone_label: string;
  excerpt: string;
  reason: string;
  attack_type: string;
  severity: string;
}

interface AttackTypeInfo {
  key: string;
  label: string;
  severity: string;
}

interface RecommendedRecipient {
  id: string;
  name: string;
  kind: string;
  email: string;
  portal_url: string;
}

interface FraudVerdict {
  id: string;
  risk_score: number;
  risk_level: string;
  fraud_type: string;
  fraud_type_label: string;
  channel_detected: string;
  analysis_engine: string;
  signals: Array<{ type: string; detail: string; points: number }>;
  suspicious_parts?: SuspiciousPart[];
  attack_types?: AttackTypeInfo[];
  explanation: string[];
  recommendations: string[];
  already_clicked_steps: string[];
  emergency_playbooks?: Record<EmergencyScenarioKey, string[]>;
  extracted_urls?: ExtractedUrlItem[];
  phone_numbers?: Array<{ number: string; flags: string[] }>;
  email_forensics?: EmailForensicsInfo | null;
  recommended_recipients?: RecommendedRecipient[];
  tutor_lesson_id: string;
  confidence: number;
  limits: string;
  stored: boolean;
  browser_links_opened: boolean;
}

const PRESET_SCAM_EXAMPLES: Array<{
  id: string;
  labelFr: string;
  labelEn: string;
  kind: FraudChannelKind;
  content: string;
  formUrl?: string;
  formPurpose?: string;
}> = [
  {
    id: "eml_spoof",
    labelFr: "Email usurpé (Objet + Émetteur + Corps)",
    labelEn: "Spoofed Email (Subject + Sender + Body)",
    kind: "eml",
    content:
      "From: \"BIAT Sécurité\" <alerte@support-client-info.top>\n" +
      "Reply-To: verify@secure-biat-update.xyz\n" +
      "Authentication-Results: mx.example; spf=fail; dkim=fail; dmarc=fail\n" +
      "Subject: URGENT : Compte suspendu — confirmez votre code OTP sous 24h\n" +
      "Content-Type: text/html; charset=utf-8\n\n" +
      "<p>Votre accès sera désactivé sous 24h. Confirmez votre carte et code OTP via <a href=\"http://b1at-verif.xyz/otp\">https://www.biat.com.tn/securite</a>.</p>",
  },
  {
    id: "sms_delivery",
    labelFr: "SMS Colis / Douane",
    labelEn: "SMS Parcel / Customs",
    kind: "sms",
    content:
      "URGENT Poste Tunisienne: Votre colis TN-84920 est bloqué en douane. Payez 3,5 TND sous 24h et validez votre carte sur http://p0ste-tn-verif.xyz/login",
  },
  {
    id: "whatsapp_d17",
    labelFr: "Message WhatsApp / D17",
    labelEn: "WhatsApp / D17 trap",
    kind: "messaging",
    content:
      "Bonjour, j'achète votre article sur Tayara. Pour recevoir le paiement sur D17 / Flouci immédiatement, ouvrez ce lien https://bit.ly/3xRecevoirD17 et scannez ce QR code avec votre code PIN.",
  },
  {
    id: "extortion",
    labelFr: "Harcèlement / Chantage",
    labelEn: "Harassment / Blackmail",
    kind: "text",
    content:
      "Votre webcam a enregistré une vidéo intime. Si vous ne versez pas 900 USD en bitcoin (BTC) sous 48h, je vais publier vos photos et diffuser à vos contacts.",
  },
  {
    id: "form_excessive",
    labelFr: "Formulaire piégé (Champs excessifs)",
    labelEn: "Risky Form (Excessive fields)",
    kind: "form",
    formUrl: "https://shop.example.com/newsletter",
    formPurpose: "inscription newsletter",
    content:
      "<form action=\"http://shop-promo-verif.xyz/submit\">\n" +
      "  <label for=\"email\">Adresse Email</label><input id=\"email\" name=\"email\" type=\"email\" required />\n" +
      "  <label for=\"cin\">Numéro CIN</label><input id=\"cin\" name=\"cin\" type=\"text\" required />\n" +
      "  <label for=\"phone\">Téléphone</label><input id=\"phone\" name=\"phone\" type=\"tel\" />\n" +
      "  <label><input type=\"checkbox\" name=\"partners\" checked /> Recevoir les offres de nos partenaires marketing</label>\n" +
      "</form>",
  },
  {
    id: "clean_msg",
    labelFr: "Message légitime (test)",
    labelEn: "Legitimate notice (test)",
    kind: "text",
    content:
      "Information La Poste Tunisienne : votre recommandé est disponible au guichet habituel sur présentation de votre pièce d'identité. Suivi officiel sur https://www.poste.tn",
  },
];

function FraudPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [content, setContent] = useState(PRESET_SCAM_EXAMPLES[0].content);
  const [inputKind, setInputKind] = useState<FraudChannelKind>("eml");
  const [formUrl, setFormUrl] = useState("");
  const [formPurpose, setFormPurpose] = useState("inscription newsletter");
  const [doNotKeep, setDoNotKeep] = useState(true);
  const [useAi, setUseAi] = useState(true);
  const [loading, setLoading] = useState(false);
  const [verdict, setVerdict] = useState<FraudVerdict | null>(null);
  const [alreadyClicked, setAlreadyClicked] = useState(false);
  const [emergencyKey, setEmergencyKey] = useState<EmergencyScenarioKey>("clicked_link");
  const [selectedRecipient, setSelectedRecipient] = useState("rec-tuncert");
  const [createdReportId, setCreatedReportId] = useState<string | null>(null);
  const [screenshotPreview, setScreenshotPreview] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (screenshotPreview) URL.revokeObjectURL(screenshotPreview);
    };
  }, [screenshotPreview]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.name.endsWith(".eml") || file.name.endsWith(".msg") || file.name.endsWith(".txt") || file.name.endsWith(".html")) {
      if (screenshotPreview) {
        URL.revokeObjectURL(screenshotPreview);
        setScreenshotPreview(null);
      }
      const nextKind: FraudChannelKind = file.name.endsWith(".html")
        ? "form"
        : file.name.endsWith(".msg")
        ? "msg"
        : file.name.endsWith(".eml")
        ? "eml"
        : "text";
      setInputKind(nextKind);
      const text = await file.text();
      setContent(text.slice(0, 20000));
      pushToast(
        tr(`Fichier ${file.name} chargé pour inspection`, `File ${file.name} loaded for inspection`),
        "info"
      );
    } else if (file.type.startsWith("image/")) {
      if (screenshotPreview) URL.revokeObjectURL(screenshotPreview);
      setScreenshotPreview(URL.createObjectURL(file));
      setInputKind("screenshot");
      setContent("");
      pushToast(
        tr(
          "Capture chargée localement : collez ou recopiez le texte/lien visible sur l'image pour l'inspecter.",
          "Screenshot loaded locally: type or paste the visible text/URL from the image."
        ),
        "info"
      );
    }
  };

  const mapFormToVerdict = (formRes: FormAnalysisResult): FraudVerdict => {
    const suspiciousParts: SuspiciousPart[] = [];
    const attackTypes: AttackTypeInfo[] = [];

    for (const f of formRes.fields) {
      if (!f.necessary) {
        suspiciousParts.push({
          zone: "form_field",
          zone_label: `Champ de saisie (${f.label || f.name})`,
          excerpt: `${f.label || f.name} [${f.type}${f.required ? ", obligatoire" : ""}]`,
          reason: f.justification,
          attack_type: "collecte_abusive",
          severity: f.sensitivity === "critical" ? "critical" : "high",
        });
      }
    }
    for (const dp of formRes.dark_patterns) {
      suspiciousParts.push({
        zone: "form_field",
        zone_label: `Piège d'interface (${dp.pattern})`,
        excerpt: dp.detail,
        reason: dp.detail,
        attack_type: "collecte_abusive",
        severity: dp.severity === "high" ? "high" : "moderate",
      });
    }
    if (formRes.technical_checks.typosquat_risk || !formRes.technical_checks.https) {
      attackTypes.push({
        key: "phishing",
        label: tr("Phishing / Formulaire non sécurisé ou typosquat", "Phishing / Insecure or Typosquat Form"),
        severity: "critical",
      });
    }
    if (suspiciousParts.length > 0) {
      attackTypes.push({
        key: "collecte_abusive",
        label: tr("Collecte abusive de données & Dark Patterns", "Excessive Data Collection & Dark Patterns"),
        severity: formRes.risk_score >= 65 ? "critical" : "high",
      });
    }

    const level = formRes.risk_score >= 75 ? "critical" : formRes.risk_score >= 50 ? "high" : formRes.risk_score >= 25 ? "moderate" : "low";
    return {
      id: `form-${Date.now()}`,
      risk_score: formRes.risk_score,
      risk_level: level,
      fraud_type: "collecte_abusive",
      fraud_type_label: formRes.verdict?.title || tr("Audit de formulaire & champs de saisie", "Form & Input Field Audit"),
      channel_detected: "form",
      analysis_engine: formRes.analysis_engine || "hybrid_ai",
      signals: (formRes.score_breakdown || []).map((s) => ({ type: "form", detail: s.label, points: s.points })),
      suspicious_parts: suspiciousParts,
      attack_types: attackTypes,
      explanation: suspiciousParts.map((p) => `${p.zone_label} : ${p.reason}`),
      recommendations: formRes.recommendations,
      already_clicked_steps: [
        tr("1. Si vous avez déjà envoyé des identifiants ou données bancaires sur un formulaire non chiffré ou suspect, changez votre mot de passe.", "1. If you submitted credentials on an unencrypted or suspicious form, change your password."),
        tr("2. Exercez votre droit d'opposition ou d'effacement via Lettres RGPD.", "2. Request data deletion via GDPR Letters."),
      ],
      tutor_lesson_id: "lesson-rgpd-01",
      confidence: 0.9,
      limits: tr("Valeurs saisies jamais stockées ni transmises à un LLM.", "Typed values are never stored or sent to an LLM."),
      stored: !doNotKeep,
      browser_links_opened: false,
      recommended_recipients: [
        { id: "rec-inpdp", name: "INPDP — Protection des Données", kind: "DPA", email: "contact@inpdp.nat.tn", portal_url: "https://www.inpdp.nat.tn/" },
        { id: "rec-tuncert", name: "ANSI / TunCERT", kind: "CERT", email: "cert@ansi.tn", portal_url: "https://www.ansi.tn/" },
      ],
    };
  };

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (inputKind === "form") {
      if (!formUrl.trim() && !content.trim()) {
        pushToast(tr("Indiquez une URL ou collez le code HTML du formulaire.", "Provide a form URL or paste its HTML."), "info");
        return;
      }
      setLoading(true);
      setCreatedReportId(null);
      try {
        const res = await apiFetch<FormAnalysisResult>("/api/v1/forms/analyze", {
          method: "POST",
          body: JSON.stringify({
            url: formUrl.trim(),
            html: content,
            purpose: formPurpose.trim() || "inscription",
            input_mode: formUrl.trim() ? "url" : "html",
            do_not_keep: doNotKeep,
          }),
        });
        setVerdict(mapFormToVerdict(res));
        setAlreadyClicked(false);
        setSelectedRecipient("rec-inpdp");
        pushToast(tr("Audit du formulaire terminé", "Form audit complete"), "success");
      } catch (err) {
        pushToast(err instanceof Error ? err.message : tr("Erreur d'audit formulaire", "Form audit failed"), "error");
      } finally {
        setLoading(false);
      }
      return;
    }

    if (!content.trim()) {
      pushToast(tr("Saisissez ou collez le contenu à analyser.", "Enter or paste content to analyze."), "info");
      return;
    }
    setLoading(true);
    setCreatedReportId(null);
    try {
      const res = await apiFetch<FraudVerdict>("/api/v1/fraud/analyze", {
        method: "POST",
        body: JSON.stringify({
          content,
          input_kind: inputKind,
          do_not_keep: doNotKeep,
          use_ai: useAi,
        }),
      });
      setVerdict(res);
      setAlreadyClicked(false);
      if (res.fraud_type === "bank_otp_fraud" || res.fraud_type === "marketplace_payment_scam") {
        setEmergencyKey("shared_otp_or_card");
      } else if (res.email_forensics?.dangerous_attachments?.length) {
        setEmergencyKey("opened_attachment");
      } else {
        setEmergencyKey("clicked_link");
      }
      if (res.recommended_recipients?.length) {
        setSelectedRecipient(res.recommended_recipients[0].id);
      }
      pushToast(
        tr(
          "Inspection terminée (zéro lien ouvert)",
          "Inspection finished (zero links opened)"
        ),
        "success"
      );
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur d'analyse", "Analysis failed"), "error");
    } finally {
      setLoading(false);
    }
  };

  const assistReport = async (recipientId: string) => {
    if (!verdict) return;
    try {
      const defangedUrls = (verdict.extracted_urls || []).map((u) => u.defanged);
      const res = await apiFetch<{ report_id: string }>("/api/v1/fraud/assist-report", {
        method: "POST",
        body: JSON.stringify({
          verdict_id: verdict.id,
          recipient_id: recipientId,
          summary: verdict.explanation.join(" ; "),
          fraud_type_label: verdict.fraud_type_label,
          defanged_urls: defangedUrls,
        }),
      });
      setCreatedReportId(res.report_id);
      pushToast(
        tr(
          `Brouillon de signalement créé (${res.report_id.slice(0, 8)})`,
          `Report draft created (${res.report_id.slice(0, 8)})`
        ),
        "success"
      );
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Échec création brouillon", "Draft creation failed"), "error");
    }
  };

  const channelTabs: Array<{ id: FraudChannelKind; label: string }> = [
    { id: "eml", label: tr("Email (.eml / texte)", "Email (.eml / text)") },
    { id: "sms", label: "SMS" },
    { id: "messaging", label: tr("Message / WhatsApp", "Message / WhatsApp") },
    { id: "url", label: tr("Lien / URL", "Link / URL") },
    { id: "screenshot", label: tr("Capture d'écran", "Screenshot") },
    { id: "form", label: tr("Formulaire (Champs)", "Form (Inputs)") },
  ];

  const playbookSteps =
    verdict?.emergency_playbooks?.[emergencyKey] || verdict?.already_clicked_steps || [];

  const isDangerous = verdict && (verdict.risk_level === "critical" || verdict.risk_level === "high");

  return (
    <div className="space-y-6 pg-animate-up">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="landing-kicker">
            {tr("Section 02 · Agent Anti-Fraude & Conformité", "Section 02 · Fraud & Form Inspector Agent")}
          </p>
          <h1 className="check-title flex items-center gap-2.5">
            <ShieldAlert className="w-7 h-7 text-rose-600 dark:text-rose-400 shrink-0" />
            {tr("Inspecteur Multi-Supports (Email, Message, Lien, Formulaire)", "Multi-Surface Fraud Inspector")}
          </h1>
          <p className="check-intro !mb-0 max-w-3xl">
            {tr(
              "Détecte exactement les parties suspectes (objet, adresse émetteur, corps d'e-mail, liens piégés ou champs de saisie d'un formulaire) et identifie le type d'attaque (usurpation, harcèlement, phishing, collecte abusive) avec score 0–100.",
              "Pinpoints suspicious fragments (email subject, sender, body, links, or form input fields) and identifies attack types (impersonation, harassment, phishing, excessive collection) with a 0–100 risk score."
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="emerald">
            <Link2Off className="w-3.5 h-3.5" /> {tr("Liens neutralisés (hxxp)", "Links defanged")}
          </Badge>
          <Badge variant="slate">
            <Lock className="w-3.5 h-3.5" /> {tr("Zéro ouverture navigateur", "Zero link visits")}
          </Badge>
        </div>
      </div>

      {/* Quick multi-channel presets */}
      <div className="space-y-2">
        <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
          {tr("Tester un cas concret en 1 clic :", "Test a real scenario in 1 click:")}
        </div>
        <div className="flex flex-wrap gap-2">
          {PRESET_SCAM_EXAMPLES.map((ex) => (
            <button
              key={ex.id}
              type="button"
              onClick={() => {
                if (screenshotPreview) {
                  URL.revokeObjectURL(screenshotPreview);
                  setScreenshotPreview(null);
                }
                setInputKind(ex.kind);
                setContent(ex.content);
                if (ex.formUrl !== undefined) setFormUrl(ex.formUrl);
                if (ex.formPurpose !== undefined) setFormPurpose(ex.formPurpose);
              }}
              className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-white border border-slate-300 hover:border-slate-900 text-slate-800 cursor-pointer transition-colors"
            >
              {tr(ex.labelFr, ex.labelEn)}
            </button>
          ))}
        </div>
      </div>

      <Card className="p-6 space-y-4 border-2 border-slate-900 shadow-[5px_5px_0_#12151f]">
        <form onSubmit={analyze} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {channelTabs.map((k) => (
                <button
                  key={k.id}
                  type="button"
                  onClick={() => setInputKind(k.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold border cursor-pointer transition-colors ${
                    inputKind === k.id
                      ? "bg-slate-900 text-white border-slate-900"
                      : "bg-white text-slate-600 border-slate-300 hover:border-slate-900"
                  }`}
                >
                  {k.label}
                </button>
              ))}
            </div>

            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-slate-50 hover:bg-slate-100 text-xs font-semibold cursor-pointer">
              <Upload className="w-3.5 h-3.5" /> {tr("Importer fichier (.eml / .html / image)", "Import file (.eml / .html / image)")}
              <input type="file" accept=".eml,.msg,.txt,.html,image/*" onChange={handleFileUpload} className="hidden" />
            </label>
          </div>

          {inputKind === "form" && (
            <div className="grid sm:grid-cols-2 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  {tr("URL du formulaire (optionnel si HTML collé)", "Form URL (optional if pasting HTML)")}
                </label>
                <input
                  type="url"
                  value={formUrl}
                  onChange={(e) => setFormUrl(e.target.value)}
                  placeholder="https://exemple.com/inscription"
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  {tr("Finalité déclarée du formulaire", "Stated form purpose")}
                </label>
                <input
                  type="text"
                  value={formPurpose}
                  onChange={(e) => setFormPurpose(e.target.value)}
                  placeholder="inscription newsletter, livraison, candidature..."
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-xs"
                />
              </div>
            </div>
          )}

          {screenshotPreview && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 flex flex-col sm:flex-row gap-3 items-start">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={screenshotPreview}
                alt={tr("Aperçu local de la capture", "Local screenshot preview")}
                className="max-h-40 rounded-lg border border-slate-200 object-contain bg-white"
              />
              <div className="text-xs text-slate-600 space-y-1">
                <div className="font-semibold text-slate-800 flex items-center gap-1.5">
                  <ImageIcon className="w-4 h-4 text-[#2457FF]" />
                  {tr("Aperçu local uniquement", "Local preview only")}
                </div>
                <p>
                  {tr(
                    "Collez ou saisissez ci-dessous le texte, l'objet, l'expéditeur ou le lien visible sur cette capture.",
                    "Paste or type the visible text, sender, or URL from this screenshot below."
                  )}
                </p>
              </div>
            </div>
          )}

          <textarea
            rows={6}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-slate-50 font-mono"
            placeholder={
              inputKind === "form"
                ? tr("Collez le HTML du formulaire (<form>...</form>) ou laissez vide si vous avez fourni une URL...", "Paste form HTML (<form>...</form>) or leave empty if URL is provided...")
                : tr("Collez l'email complet (Objet/From/Corps), le SMS/message WhatsApp, ou le lien suspect...", "Paste full email (Subject/From/Body), SMS/WhatsApp message, or suspicious URL...")
            }
          />

          <div className="grid md:grid-cols-2 gap-3">
            <ConsentSwitch
              checked={doNotKeep}
              onChange={setDoNotKeep}
              label={tr("Mode « Ne pas conserver »", "'Do not keep' privacy mode")}
              description={tr("Rien n'est enregistré en base si activé.", "Nothing is persisted to the database when enabled.")}
            />
            {inputKind !== "form" && (
              <ConsentSwitch
                checked={useAi}
                onChange={setUseAi}
                label={tr("Analyse IA hybride locale", "Local hybrid AI analysis")}
                description={tr("Masque les identifiants avant enrichissement sémantique local.", "Masks personal details before local AI enrichment.")}
              />
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2.5 rounded-xl bg-[#0f766e] dark:bg-teal-500 hover:bg-teal-800 dark:hover:bg-teal-400 disabled:opacity-60 text-white dark:text-slate-950 text-sm font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722] cursor-pointer transition-all"
          >
            {loading
              ? tr("Inspection par l'agent en cours...", "Agent inspection running...")
              : inputKind === "form"
              ? tr("Inspecter les champs du formulaire", "Inspect form fields")
              : tr("Lancer l'inspection anti-fraude", "Run fraud inspection")}
          </button>
        </form>
      </Card>

      {verdict && (
        <Card className="p-6 space-y-6 border-2 border-slate-900">
          {/* Top Danger / Attack Type Verdict Banner */}
          <div
            className={`p-4 rounded-2xl border-2 flex flex-wrap items-center justify-between gap-3 ${
              isDangerous
                ? "bg-rose-50 border-rose-300 text-rose-950"
                : verdict.risk_level === "moderate"
                ? "bg-amber-50 border-amber-300 text-amber-950"
                : "bg-emerald-50 border-emerald-300 text-emerald-950"
            }`}
          >
            <div className="flex items-start gap-3">
              {isDangerous ? (
                <ShieldAlert className="w-6 h-6 text-rose-600 shrink-0 mt-0.5" />
              ) : verdict.risk_level === "moderate" ? (
                <AlertTriangle className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" />
              ) : (
                <ShieldCheck className="w-6 h-6 text-emerald-600 shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <div className="font-extrabold text-sm sm:text-base">
                  {isDangerous
                    ? tr("ALERTE : Menace / Fraude détectée — Ne cliquez pas", "ALERT: Threat / Fraud detected — Do not click")
                    : verdict.risk_level === "moderate"
                    ? tr("VIGILANCE : Éléments suspects détectés", "CAUTION: Suspicious elements detected")
                    : tr("FAIBLE RISQUE : Aucun indice fort détecté", "LOW RISK: No strong fraud indicators")}
                </div>
                <div className="text-xs font-semibold opacity-90">
                  {verdict.fraud_type_label} • {tr("Support :", "Surface:")} <strong className="uppercase">{verdict.channel_detected}</strong>
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {verdict.attack_types?.map((atk) => (
                <Badge key={atk.key} variant={atk.severity === "critical" ? "rose" : atk.severity === "high" ? "amber" : "indigo"}>
                  {atk.label}
                </Badge>
              ))}
              <Badge variant={verdict.analysis_engine.startsWith("hybrid_ai") ? "indigo" : "slate"}>
                <Sparkles className="w-3 h-3" /> {verdict.analysis_engine}
              </Badge>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <RiskGauge score={verdict.risk_score} label={`${tr("Score risque", "Risk score")}: ${verdict.risk_level.toUpperCase()}`} />
            <div className="text-xs text-slate-500 space-y-1 text-end">
              <div>{tr("Stocké en base", "Stored in DB")}: <strong>{verdict.stored ? tr("Oui", "Yes") : tr("Non (confidentiel)", "No (privacy mode)")}</strong></div>
              <div>{tr("Ouverture liens", "Links opened")}: <strong>{String(verdict.browser_links_opened)}</strong></div>
              <div>{tr("Confiance", "Confidence")}: <strong>{Math.round(verdict.confidence * 100)}%</strong></div>
            </div>
          </div>

          {/* LOCALIZED SUSPICIOUS PARTS DETECTED BY THE AGENT */}
          {verdict.suspicious_parts && verdict.suspicious_parts.length > 0 && (
            <div className="space-y-3">
              <div className="text-xs font-extrabold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                <Crosshair className="w-4 h-4 text-rose-600" />
                {tr(
                  `Parties suspectes localisées par l'agent (${verdict.suspicious_parts.length})`,
                  `Suspicious fragments pinpointed by the agent (${verdict.suspicious_parts.length})`
                )}
              </div>
              <div className="grid md:grid-cols-2 gap-3">
                {verdict.suspicious_parts.map((part, idx) => (
                  <div
                    key={idx}
                    className={`p-3.5 rounded-2xl border space-y-1.5 ${
                      part.severity === "critical"
                        ? "bg-rose-50/70 border-rose-200"
                        : part.severity === "high"
                        ? "bg-amber-50/70 border-amber-200"
                        : "bg-slate-50 border-slate-200"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
                        {part.zone === "form_field" && <ClipboardCheck className="w-3.5 h-3.5 text-[#2457FF]" />}
                        {part.zone_label}
                      </span>
                      <Badge variant={part.severity === "critical" ? "rose" : part.severity === "high" ? "amber" : "slate"}>
                        {part.attack_type}
                      </Badge>
                    </div>
                    <div className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 font-mono text-xs text-rose-900 break-all">
                      {part.excerpt}
                    </div>
                    <p className="text-xs text-slate-700">{part.reason}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Forensic Inspection Details: Defanged URLs, Email Headers, Phone Numbers */}
          {(verdict.extracted_urls?.length || verdict.email_forensics?.has_headers || verdict.phone_numbers?.length) ? (
            <div className="grid lg:grid-cols-2 gap-4">
              {verdict.extracted_urls && verdict.extracted_urls.length > 0 && (
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-600 flex items-center gap-1.5">
                    <Link2Off className="w-4 h-4 text-rose-600" />
                    {tr("Liens extraits et neutralisés (non cliquables)", "Extracted & defanged links (non-clickable)")}
                  </div>
                  <div className="space-y-2">
                    {verdict.extracted_urls.map((u, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-white border border-slate-200 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <code className="font-mono text-slate-800 break-all">{u.defanged}</code>
                          <Badge variant={u.risk_level === "critical" || u.risk_level === "high" ? "rose" : u.risk_level === "moderate" ? "amber" : "emerald"}>
                            {u.risk_level}
                          </Badge>
                        </div>
                        {u.flags.length > 0 && (
                          <div className="text-[11px] text-rose-700 font-medium">{u.flags.join(" • ")}</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {verdict.email_forensics && (verdict.email_forensics.has_headers || verdict.email_forensics.dangerous_attachments.length > 0 || verdict.email_forensics.mismatched_anchors.length > 0) && (
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-600 flex items-center gap-1.5">
                    <MailCheck className="w-4 h-4 text-[#0f766e] dark:text-teal-400" />
                    {tr("Inspection technique de l'e-mail", "Email technical forensics")}
                  </div>
                  <div className="text-xs space-y-1 text-slate-700">
                    {verdict.email_forensics.subject_header && (
                      <div><strong>{tr("Objet :", "Subject:")}</strong> {verdict.email_forensics.subject_header}</div>
                    )}
                    {verdict.email_forensics.from_header && (
                      <div className="flex flex-wrap items-center gap-2">
                        <span><strong>From :</strong> <span className="font-mono">{verdict.email_forensics.from_header}</span></span>
                        {verdict.email_forensics.display_name_spoofing && (
                          <Badge variant="rose">{tr("Nom usurpé", "Spoofed name")}</Badge>
                        )}
                      </div>
                    )}
                    {verdict.email_forensics.reply_to && (
                      <div className="flex flex-wrap items-center gap-2">
                        <span><strong>Reply-To :</strong> <span className="font-mono">{verdict.email_forensics.reply_to}</span></span>
                        {verdict.email_forensics.reply_to_mismatch && (
                          <Badge variant="rose">{tr("Différent du From", "Mismatch")}</Badge>
                        )}
                      </div>
                    )}
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Badge variant={verdict.email_forensics.spf === "fail" ? "rose" : verdict.email_forensics.spf === "pass" ? "emerald" : "slate"}>
                        SPF: {verdict.email_forensics.spf}
                      </Badge>
                      <Badge variant={verdict.email_forensics.dkim === "fail" ? "rose" : verdict.email_forensics.dkim === "pass" ? "emerald" : "slate"}>
                        DKIM: {verdict.email_forensics.dkim}
                      </Badge>
                      <Badge variant={verdict.email_forensics.dmarc === "fail" ? "rose" : verdict.email_forensics.dmarc === "pass" ? "emerald" : "slate"}>
                        DMARC: {verdict.email_forensics.dmarc}
                      </Badge>
                    </div>
                    {verdict.email_forensics.dangerous_attachments.length > 0 && (
                      <div className="pt-1 text-rose-700 font-semibold flex items-center gap-1">
                        <FileWarning className="w-3.5 h-3.5" />
                        {tr("Pièces jointes à risque :", "Risky attachments:")}{" "}
                        {verdict.email_forensics.dangerous_attachments.join(", ")}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {verdict.phone_numbers && verdict.phone_numbers.length > 0 && (
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-600 flex items-center gap-1.5">
                    <Phone className="w-4 h-4 text-slate-700" />
                    {tr("Numéros repérés", "Phone numbers spotted")}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {verdict.phone_numbers.map((p, idx) => (
                      <Badge key={idx} variant={p.flags.length ? "amber" : "slate"}>
                        {p.number} {p.flags.length ? `(${p.flags.join(", ")})` : ""}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : null}

          <div className="grid md:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <h4 className="font-bold text-sm text-slate-900">{tr("Signaux & Explication", "Signals & Explanation")}</h4>
              <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                {verdict.explanation.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>

            <div className="p-4 rounded-xl bg-emerald-50/50 border border-emerald-200 space-y-2">
              <h4 className="font-bold text-sm text-slate-900">{tr("Mesures de protection immédiates", "Immediate protection steps")}</h4>
              <ul className="list-disc list-inside text-xs text-slate-800 space-y-1">
                {verdict.recommendations.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="space-y-3 pt-2 border-t border-slate-100">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setAlreadyClicked(!alreadyClicked)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-950 text-xs font-semibold cursor-pointer"
              >
                <AlertTriangle className="w-4 h-4" />
                {tr("J'ai déjà cliqué / saisi des infos — Plan d'urgence", "I already clicked / submitted — Emergency plan")}
              </button>

              <Link
                href={`/tutor?lesson=${encodeURIComponent(verdict.tutor_lesson_id || "lesson-phishing-01")}`}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#0f766e] text-xs font-semibold"
              >
                <GraduationCap className="w-4 h-4" /> {tr("Cours Tuteur adapté", "Relevant Tutor lesson")}
              </Link>
            </div>

            <div className="flex flex-wrap items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <span className="text-xs font-semibold text-slate-700">
                {tr("Signaler cet incident à :", "Report this incident to:")}
              </span>
              <select
                value={selectedRecipient}
                onChange={(e) => setSelectedRecipient(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-800"
              >
                {(verdict.recommended_recipients?.length
                  ? verdict.recommended_recipients
                  : [{ id: "rec-tuncert", name: "ANSI / TunCERT — Agence Nationale de la Sécurité Informatique", kind: "CERT" }]
                ).map((rec) => (
                  <option key={rec.id} value={rec.id}>
                    {rec.name} ({rec.kind})
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => assistReport(selectedRecipient)}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#0f1722] dark:bg-teal-500 hover:bg-[#0f766e] text-white dark:text-slate-950 text-xs font-semibold cursor-pointer transition-colors"
              >
                <Send className="w-3.5 h-3.5" /> {tr("Préparer le signalement", "Prepare report draft")}
              </button>
              {createdReportId && (
                <Link
                  href="/reports"
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                >
                  {tr("Finaliser dans Signalements", "Finalize in Reports")} <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              )}
            </div>
          </div>

          {alreadyClicked && (
            <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-sm text-rose-950">
                  {tr("Quelle action avez-vous effectuée ?", "What action did you take?")}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      { key: "clicked_link", label: tr("Cliqué sur le lien", "Clicked link") },
                      { key: "entered_credentials", label: tr("Saisi mot de passe", "Entered password") },
                      { key: "shared_otp_or_card", label: tr("Donné OTP / Carte / D17", "Shared OTP / Card") },
                      { key: "opened_attachment", label: tr("Ouvert pièce jointe", "Opened attachment") },
                    ] as const
                  ).map((item) => (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => setEmergencyKey(item.key)}
                      className={`px-2.5 py-1 rounded-lg text-xs font-semibold border cursor-pointer ${
                        emergencyKey === item.key
                          ? "bg-rose-700 text-white border-rose-700"
                          : "bg-white text-rose-900 border-rose-200 hover:bg-rose-100/60"
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-1.5 pt-1">
                {playbookSteps.map((s, i) => (
                  <p key={i} className="text-xs text-rose-950 font-medium">
                    {s}
                  </p>
                ))}
              </div>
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
