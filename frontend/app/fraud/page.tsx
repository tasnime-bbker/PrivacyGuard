"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ShieldAlert,
  ShieldCheck,
  Upload,
  Send,
  GraduationCap,
  AlertTriangle,
  Link2Off,
  Phone,
  ArrowRight,
  Image as ImageIcon,
  Crosshair,
  ClipboardCheck,
  CheckCircle2,
  X,
  RotateCcw,
} from "lucide-react";
import { apiFetch, type FormAnalysisResult } from "@/lib/api-client";
import { Badge, Card, ConsentSwitch, RiskGauge, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

type FraudSurface = "email" | "sms_msg" | "form";
type InputMethod = "paste" | "file" | "link";
type EmergencyScenarioKey = "clicked_link" | "entered_credentials" | "shared_otp_or_card" | "opened_attachment";

interface ExtractedUrlItem {
  defanged: string;
  original_host: string;
  scheme: string;
  risk_level: string;
  flags: string[];
}

interface SenderTrustInfo {
  sender_email: string;
  sender_domain: string;
  display_name: string;
  is_official_brand: boolean;
  matched_official_domain: string;
  display_name_spoofing: boolean;
  mx_valid: boolean;
  spf_present: boolean;
  dmarc_present: boolean;
  status: "verified_official" | "authenticated_domain" | "unverified" | "spoofed";
  summary: string;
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
  sender_trust?: SenderTrustInfo | null;
  extracted_text?: string;
  signals: Array<{ type: string; detail: string; points: number }>;
  suspicious_parts?: SuspiciousPart[];
  attack_types?: AttackTypeInfo[];
  explanation: string[];
  recommendations: string[];
  already_clicked_steps: string[];
  emergency_playbooks?: Record<EmergencyScenarioKey, string[]>;
  extracted_urls?: ExtractedUrlItem[];
  phone_numbers?: Array<{ number: string; flags: string[] }>;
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
  surface: FraudSurface;
  content: string;
  formPurpose?: string;
}> = [
  {
    id: "eml_spoof",
    labelFr: "Email usurpé (Objet + Émetteur + Corps)",
    labelEn: "Spoofed Email (Subject + Sender + Body)",
    surface: "email",
    content:
      "From: \"BIAT Sécurité\" <alerte@support-client-info.top>\n" +
      "Reply-To: verify@secure-biat-update.xyz\n" +
      "Authentication-Results: mx.example; spf=fail; dkim=fail; dmarc=fail\n" +
      "Subject: URGENT : Compte suspendu — confirmez votre code OTP sous 24h\n" +
      "Content-Type: text/html; charset=utf-8\n\n" +
      "<p>Votre accès sera désactivé sous 24h. Confirmez votre carte et code OTP via <a href=\"http://b1at-verif.xyz/otp\">https://www.biat.com.tn/securite</a>.</p>",
  },
  {
    id: "eml_safe_auth",
    labelFr: "Email authentique (Confirmation Supabase)",
    labelEn: "Authentic Email (Supabase Confirmation)",
    surface: "email",
    content:
      "From: Supabase Auth <noreply@mail.app.supabase.io>\n" +
      "Subject: Confirm your email address\n\n" +
      "Follow the link below to confirm this email address and finish signing up.",
  },
  {
    id: "sms_delivery",
    labelFr: "SMS Colis / Douane",
    labelEn: "SMS Parcel / Customs",
    surface: "sms_msg",
    content:
      "URGENT Poste Tunisienne: Votre colis TN-84920 est bloqué en douane. Payez 3,5 TND sous 24h et validez votre carte sur http://p0ste-tn-verif.xyz/login",
  },
  {
    id: "whatsapp_d17",
    labelFr: "Message WhatsApp / D17",
    labelEn: "WhatsApp / D17 trap",
    surface: "sms_msg",
    content:
      "Bonjour, j'achète votre article sur Tayara. Pour recevoir le paiement sur D17 / Flouci immédiatement, ouvrez ce lien https://bit.ly/3xRecevoirD17 et scannez ce QR code avec votre code PIN.",
  },
  {
    id: "extortion",
    labelFr: "Harcèlement / Chantage",
    labelEn: "Harassment / Blackmail",
    surface: "sms_msg",
    content:
      "Votre webcam a enregistré une vidéo intime. Si vous ne versez pas 900 USD en bitcoin (BTC) sous 48h, je vais publier vos photos et diffuser à vos contacts.",
  },
  {
    id: "form_excessive",
    labelFr: "Formulaire piégé (Champs excessifs)",
    labelEn: "Risky Form (Excessive fields)",
    surface: "form",
    formPurpose: "inscription newsletter",
    content:
      "<form action=\"http://shop-promo-verif.xyz/submit\">\n" +
      "  <label for=\"email\">Adresse Email</label><input id=\"email\" name=\"email\" type=\"email\" required />\n" +
      "  <label for=\"cin\">Numéro CIN</label><input id=\"cin\" name=\"cin\" type=\"text\" required />\n" +
      "  <label for=\"phone\">Téléphone</label><input id=\"phone\" name=\"phone\" type=\"tel\" />\n" +
      "  <label><input type=\"checkbox\" name=\"partners\" checked /> Recevoir les offres de nos partenaires marketing</label>\n" +
      "</form>",
  },
];

function FraudPage() {
  const { tr, locale } = useI18n();
  const { pushToast } = useToast();

  const [surface, setSurface] = useState<FraudSurface>("email");
  const [inputMethod, setInputMethod] = useState<InputMethod>("paste");
  const [content, setContent] = useState("");
  const [linkUrl, setLinkUrl] = useState("");

  const [uploadedFileName, setUploadedFileName] = useState<string | null>(null);
  const [screenshotPreview, setScreenshotPreview] = useState<string | null>(null);
  const [screenshotBase64, setScreenshotBase64] = useState<string | null>(null);

  const [doNotKeep, setDoNotKeep] = useState(true);
  const [useAi, setUseAi] = useState(true);
  const [loading, setLoading] = useState(false);
  const [verdict, setVerdict] = useState<FraudVerdict | null>(null);
  const verdictHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (verdict) verdictHeading.current?.focus();
  }, [verdict]);
  const [alreadyClicked, setAlreadyClicked] = useState(false);
  const [emergencyKey, setEmergencyKey] = useState<EmergencyScenarioKey>("clicked_link");
  const [selectedRecipient, setSelectedRecipient] = useState("rec-tuncert");
  const [createdReportId, setCreatedReportId] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (screenshotPreview) URL.revokeObjectURL(screenshotPreview);
    };
  }, [screenshotPreview]);

  const clearAttachment = () => {
    if (screenshotPreview) URL.revokeObjectURL(screenshotPreview);
    setScreenshotPreview(null);
    setScreenshotBase64(null);
    setUploadedFileName(null);
  };

  const resetInspector = () => {
    clearAttachment();
    setContent("");
    setLinkUrl("");
    setVerdict(null);
    setCreatedReportId(null);
    setAlreadyClicked(false);
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const lowerName = file.name.toLowerCase();
    if (file.type.startsWith("image/") || /\.(png|jpe?g|webp|bmp|gif)$/.test(lowerName)) {
      if (screenshotPreview) URL.revokeObjectURL(screenshotPreview);
      setScreenshotPreview(URL.createObjectURL(file));
      setUploadedFileName(file.name);
      const reader = new FileReader();
      reader.onload = () => {
        const res = typeof reader.result === "string" ? reader.result : "";
        setScreenshotBase64(res);
      };
      reader.readAsDataURL(file);
      pushToast(
        tr(
          `Capture « ${file.name} » prête pour lecture OCR & vérification`,
          `Screenshot '${file.name}' ready for OCR & sender verification`
        ),
        "info"
      );
      return;
    }

    if (/\.(eml|msg|txt|html?)$/.test(lowerName)) {
      clearAttachment();
      setUploadedFileName(file.name);
      const text = await file.text();
      setContent(text.slice(0, 25000));
      if (lowerName.endsWith(".html") || lowerName.endsWith(".htm")) {
        setSurface("form");
      } else if (lowerName.endsWith(".eml") || lowerName.endsWith(".msg")) {
        setSurface("email");
      }
      pushToast(
        tr(`Fichier « ${file.name} » importé`, `File '${file.name}' imported`),
        "info"
      );
      return;
    }

    pushToast(
      tr("Format non supporté (.eml, .msg, .html, .txt ou image).", "Unsupported file (.eml, .msg, .html, .txt, or image)."),
      "error"
    );
  };

  const mapFormToVerdict = (formRes: FormAnalysisResult): FraudVerdict => {
    const suspiciousParts: SuspiciousPart[] = [];
    const attackTypes: AttackTypeInfo[] = [];
    const seenCategories = new Set<string>();

    for (const rf of formRes.red_flags || []) {
      suspiciousParts.push({
        zone: rf.category,
        zone_label: rf.label,
        excerpt: rf.excerpt || rf.detail,
        reason: rf.detail,
        attack_type: rf.label,
        severity: rf.severity || "high",
      });
      if (!seenCategories.has(rf.category)) {
        seenCategories.add(rf.category);
        attackTypes.push({
          key: rf.category,
          label: rf.label,
          severity: rf.severity || "high",
        });
      }
    }

    for (const f of formRes.fields) {
      if (!f.necessary) {
        suspiciousParts.push({
          zone: "form_field",
          zone_label: `${tr("Champ", "Field")} (${f.label || f.name})`,
          excerpt: `${f.label || f.name} [${f.type}${f.required ? tr(", obligatoire", ", required") : ""}]`,
          reason: f.justification,
          attack_type: tr("Collecte abusive", "Excessive Collection"),
          severity: f.sensitivity === "critical" ? "critical" : "high",
        });
      }
    }
    for (const dp of formRes.dark_patterns) {
      if (dp.pattern === "insecure_form_action" && seenCategories.has("domain_transport_mismatch")) {
        continue;
      }
      suspiciousParts.push({
        zone: "form_field",
        zone_label: `${tr("Piège d'interface", "Dark Pattern")} (${dp.pattern})`,
        excerpt: dp.detail,
        reason: dp.detail,
        attack_type: tr("Piège d'interface", "Dark Pattern"),
        severity: dp.severity === "high" ? "high" : "moderate",
      });
    }
    if ((formRes.technical_checks.typosquat_risk || !formRes.technical_checks.https) && !seenCategories.has("domain_transport_mismatch")) {
      attackTypes.push({
        key: "phishing",
        label: tr("Phishing / Formulaire non sécurisé ou typosquat", "Phishing / Insecure or Typosquat Form"),
        severity: "critical",
      });
    }
    if (formRes.unnecessary_count > 0 && !seenCategories.has("sensitive_data_overcollection")) {
      attackTypes.push({
        key: "collecte_abusive",
        label: tr("Collecte excessive de données", "Excessive Data Collection"),
        severity: formRes.risk_score >= 65 ? "critical" : "high",
      });
    }

    const level =
      formRes.suspicion_status === "highly_suspicious" || formRes.risk_score >= 75
        ? "critical"
        : formRes.suspicion_status === "not_suspicious"
        ? "low"
        : formRes.verdict?.level === "high" || formRes.risk_score >= 55
        ? "high"
        : formRes.risk_score >= 25 || (formRes.red_flags?.length ?? 0) > 0
        ? "moderate"
        : "low";
    return {
      id: `form-${Date.now()}`,
      risk_score: formRes.risk_score,
      risk_level: level,
      fraud_type: level === "low" ? "benign" : "collecte_abusive",
      fraud_type_label: formRes.verdict?.title || tr("Audit de formulaire & champs de saisie", "Form & Input Field Audit"),
      channel_detected: "form",
      extracted_text: (formRes as FormAnalysisResult & { extracted_text?: string }).extracted_text,
      signals: (formRes.score_breakdown || []).map((s) => ({ type: "form", detail: s.label, points: s.points })),
      suspicious_parts: suspiciousParts,
      attack_types: attackTypes,
      explanation: suspiciousParts.map((p) => `${p.zone_label} : ${p.reason}`),
      recommendations: formRes.recommendations,
      already_clicked_steps: [
        tr(
          "1. Si vous avez saisi des identifiants ou données bancaires sur un formulaire non chiffré ou suspect, modifiez votre mot de passe.",
          "1. If you submitted credentials or banking details on an unencrypted or suspicious form, change your password immediately."
        ),
        tr(
          "2. Exercez votre droit d'effacement ou d'opposition via Lettres RGPD.",
          "2. Request erasure or objection via GDPR Letters."
        ),
      ],
      tutor_lesson_id: "lesson-rgpd-01",
      confidence: 0.9,
      limits: tr("Valeurs saisies jamais stockées ni transmises à un LLM.", "Typed values are never stored or sent to any LLM."),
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

    if (surface === "form") {
      const targetUrl = inputMethod === "link" ? linkUrl.trim() : "";
      const targetHtml = inputMethod === "link" ? "" : content;
      const targetImage = inputMethod === "file" && screenshotBase64 ? screenshotBase64 : undefined;

      if (!targetUrl && !targetHtml.trim() && !targetImage) {
        pushToast(
          tr("Collez le HTML, importez un fichier/capture ou saisissez le lien du formulaire.", "Paste HTML, upload a file/screenshot, or enter the form link."),
          "info"
        );
        return;
      }

      setLoading(true);
      setCreatedReportId(null);
      try {
        const res = await apiFetch<FormAnalysisResult>("/api/v1/forms/analyze", {
          method: "POST",
          body: JSON.stringify({
            url: targetUrl,
            html: targetImage ? "" : targetHtml,
            image_base64: targetImage || null,
            purpose: "auto",
            language: locale,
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

    // Email or SMS/Message surface
    const payloadImage = inputMethod === "file" && screenshotBase64 ? screenshotBase64 : null;
    const payloadUrl = inputMethod === "link" ? linkUrl.trim() : null;
    const payloadContent = inputMethod === "link" ? linkUrl.trim() : content;

    if (!payloadContent.trim() && !payloadImage && !payloadUrl) {
      pushToast(
        tr("Collez le contenu, importez un fichier/capture ou insérez un lien.", "Paste content, upload a file/screenshot, or insert a link."),
        "info"
      );
      return;
    }

    const mappedKind =
      inputMethod === "link"
        ? "url"
        : payloadImage
        ? "screenshot"
        : surface === "email"
        ? "email"
        : "sms_msg";

    setLoading(true);
    setCreatedReportId(null);
    try {
      const res = await apiFetch<FraudVerdict>("/api/v1/fraud/analyze", {
        method: "POST",
        body: JSON.stringify({
          content: payloadContent,
          input_kind: mappedKind,
          image_base64: payloadImage,
          source_url: payloadUrl,
          language: locale,
          do_not_keep: doNotKeep,
          use_ai: useAi,
        }),
      });
      setVerdict(res);
      setAlreadyClicked(false);
      if (res.fraud_type === "bank_otp_fraud" || res.fraud_type === "marketplace_payment_scam") {
        setEmergencyKey("shared_otp_or_card");
      } else {
        setEmergencyKey("clicked_link");
      }
      if (res.recommended_recipients?.length) {
        setSelectedRecipient(res.recommended_recipients[0].id);
      }
      pushToast(tr("Inspection terminée", "Inspection complete"), "success");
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
      const suspiciousFindings = (verdict.suspicious_parts || []).map(
        (p) => `[${p.zone_label}] "${p.excerpt}" — ${p.reason}`
      );
      const cleanSummary =
        verdict.suspicious_parts?.length
          ? tr(
              `${verdict.fraud_type_label} détecté sur ${verdict.channel_detected} (${verdict.suspicious_parts.length} élément(s) suspect(s) relevé(s)).`,
              `${verdict.fraud_type_label} detected on ${verdict.channel_detected} (${verdict.suspicious_parts.length} suspicious element(s) flagged).`
            )
          : verdict.explanation.join(" ; ");
      const res = await apiFetch<{ report_id: string }>("/api/v1/fraud/assist-report", {
        method: "POST",
        body: JSON.stringify({
          verdict_id: verdict.id,
          recipient_id: recipientId,
          summary: cleanSummary,
          fraud_type_label: verdict.fraud_type_label,
          defanged_urls: defangedUrls,
          risk_score: verdict.risk_score,
          risk_level: verdict.risk_level,
          channel: verdict.channel_detected,
          suspicious_findings: suspiciousFindings,
          language: locale,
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

  const surfaceOptions: Array<{ id: FraudSurface; label: string }> = [
    { id: "email", label: tr("E-mail", "Email") },
    { id: "sms_msg", label: tr("SMS ou messagerie", "Text or chat message") },
    { id: "form", label: tr("Formulaire", "Web form") },
  ];

  const inputModes: Array<{ id: InputMethod; label: string }> = [
    { id: "paste", label: tr("Coller le texte", "Paste text") },
    { id: "file", label: tr("Importer un fichier", "Upload a file") },
    { id: "link", label: tr("Saisir un lien", "Enter a link") },
  ];

  const selectedExample = inputMethod === "paste"
    ? PRESET_SCAM_EXAMPLES.find((example) => example.surface === surface && example.content === content)?.id ?? ""
    : "";

  const playbookSteps =
    verdict?.emergency_playbooks?.[emergencyKey] || verdict?.already_clicked_steps || [];

  const isDangerous = verdict && (verdict.risk_level === "critical" || verdict.risk_level === "high");
  const isSafe = verdict && verdict.risk_level === "low";

  return (
    <div className="inspection">
      <header className="pg-page-heading inspection-heading">
        <h1>{tr("Inspecteur de messages", "Message inspector")}</h1>
        <p>{tr("Vérifiez un e-mail, un SMS, un lien ou un formulaire suspect.", "Check a suspicious email, text, link, or form.")}</p>
      </header>

      <div className="pg-console-panel inspection-editor">
        <form onSubmit={analyze} className="inspection-form" aria-busy={loading}>
          <div className="inspection-bar">
            <label>{tr("Support", "Format")}
              <select className="pg-input" value={surface} disabled={loading} onChange={(event) => {
                clearAttachment();
                setContent("");
                setLinkUrl("");
                setVerdict(null);
                setCreatedReportId(null);
                setAlreadyClicked(false);
                setSurface(event.target.value as FraudSurface);
              }}>
                {surfaceOptions.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
            <label>{tr("Mode de saisie", "Input method")}
              <select className="pg-input" value={inputMethod} disabled={loading}
                onChange={(event) => setInputMethod(event.target.value as InputMethod)}>
                {inputModes.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
            <label>{tr("Essayer un exemple", "Try an example")}
              <select className="pg-input" value={selectedExample} disabled={loading} onChange={(event) => {
                const example = PRESET_SCAM_EXAMPLES.find(({ id }) => id === event.target.value);
                if (!example) return;
                clearAttachment();
                setLinkUrl("");
                setVerdict(null);
                setCreatedReportId(null);
                setSurface(example.surface);
                setInputMethod("paste");
                setContent(example.content);
              }}>
                <option value="" disabled>{tr("Choisir un exemple", "Choose an example")}</option>
                {PRESET_SCAM_EXAMPLES.map((example) => (
                  <option key={example.id} value={example.id}>{tr(example.labelFr, example.labelEn)}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="inspection-input">
            {inputMethod === "paste" && (
              <div className="inspection-message">
                <label htmlFor="inspection-text">
                  {surface === "form" ? tr("Code HTML", "HTML source") : tr("Texte à inspecter", "Text to inspect")}
                </label>
                <textarea id="inspection-text" rows={7} value={content} readOnly={loading}
                  onChange={(event) => setContent(event.target.value)}
                  placeholder={surface === "form" ? tr("Collez le code HTML ici", "Paste the HTML here")
                    : tr("Collez le contenu du message ici", "Paste the message here")} />
              </div>
            )}

            {inputMethod === "file" && (
              <div className="space-y-3">
                <label className="inspection-import flex flex-col items-center justify-center gap-2 p-6 rounded-2xl border-2 border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-900/40 hover:border-teal-600 cursor-pointer transition-colors text-center">
                  <Upload className="w-6 h-6 text-teal-700 dark:text-teal-400" />
                  <div className="text-sm font-bold text-slate-800 dark:text-slate-100">
                    {tr(
                      "Cliquez pour importer une capture d'écran ou un fichier (.eml / .html / .txt)",
                      "Click to upload a screenshot or file (.eml / .html / .txt)"
                    )}
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">
                    {tr(
                      "Les captures d'écran sont lues automatiquement (OCR) avec vérification de l'émetteur.",
                      "Screenshots are read automatically via OCR along with sender verification."
                    )}
                  </div>
                  <input
                    type="file"
                    accept=".eml,.msg,.txt,.html,.htm,image/*"
                    onChange={handleFileUpload}
                    disabled={loading}
                    className="sr-only"
                  />
                </label>

                {uploadedFileName && (
                  <div className="flex items-center justify-between gap-3 px-3.5 py-2 rounded-xl bg-teal-50/60 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-800 text-xs">
                    <span className="font-semibold text-teal-900 dark:text-teal-200 flex items-center gap-2">
                      <ImageIcon className="w-4 h-4" />
                      {uploadedFileName}
                    </span>
                    <button
                      type="button"
                      onClick={clearAttachment}
                      className="p-1 rounded-lg hover:bg-teal-100 dark:hover:bg-teal-900 text-teal-800 dark:text-teal-200"
                      title={tr("Retirer", "Remove")}
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                )}

                {screenshotPreview && (
                  <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3 flex flex-col sm:flex-row gap-3 items-start">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={screenshotPreview}
                      alt={tr("Aperçu de la capture", "Screenshot preview")}
                      className="max-h-44 rounded-lg border border-slate-200 dark:border-slate-700 object-contain bg-white"
                    />
                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      {tr(
                        "La capture sélectionnée sera analysée automatiquement par OCR et inspection anti-fraude dès que vous lancerez l'analyse.",
                        "The selected screenshot will be read automatically via OCR and analyzed when you run the inspection."
                      )}
                    </p>
                  </div>
                )}

                {!screenshotPreview && uploadedFileName && (
                  <textarea
                    rows={5}
                    aria-label={tr("Texte du fichier", "File text")}
                    readOnly={loading}
                    value={content}
                    onChange={(e) => setContent(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 text-xs bg-slate-50 dark:bg-slate-900/60 font-mono"
                  />
                )}
              </div>
            )}

            {inputMethod === "link" && (
              <div className="space-y-2">
                <label htmlFor="inspection-link" className="block text-sm font-semibold">
                  {surface === "form"
                    ? tr("URL de la page contenant le formulaire à auditer", "Web page URL containing the form to audit")
                    : tr("Lien suspect à inspecter (sans jamais l'ouvrir dans le navigateur)", "Suspicious URL to inspect safely (never opened in a browser)")}
                </label>
                <input
                  id="inspection-link"
                  type="url"
                  readOnly={loading}
                  value={linkUrl}
                  onChange={(e) => setLinkUrl(e.target.value)}
                  placeholder="https://..."
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 text-sm font-mono"
                />
              </div>
            )}

            <details className="inspection-options">
              <summary>{tr("Confidentialité et analyse", "Privacy and analysis")}</summary>
              <div className="inspection-switches">
                <ConsentSwitch
                  checked={doNotKeep}
                  onChange={setDoNotKeep}
                  label={tr("Mode « Ne pas conserver »", "'Do not keep' privacy mode")}
                  description={tr("Rien n'est enregistré en base si activé.", "Nothing is persisted to the database when enabled.")}
                />
                {surface !== "form" && (
                  <ConsentSwitch
                    checked={useAi}
                    onChange={setUseAi}
                    label={tr("Enrichissement IA contextuel local", "Local contextual AI enrichment")}
                    description={tr("Masque les données personnelles avant analyse locale.", "Masks personal details before local analysis.")}
                  />
                )}
              </div>
            </details>

            <div className="inspection-actions">
              <button
                type="submit"
                disabled={loading}
                className="pg-button"
              >
                {loading
                  ? tr("Inspection en cours…", "Inspecting…")
                  : surface === "form"
                  ? tr("Inspecter le formulaire", "Inspect form")
                  : tr("Inspecter", "Inspect")}
                <ArrowRight size={17} aria-hidden="true" />
              </button>
              {(content || linkUrl || uploadedFileName || verdict) && (
                <button
                  type="button"
                  onClick={resetInspector}
                  disabled={loading}
                  className="pg-button pg-button-secondary"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  {tr("Vider l'entrée", "Clear input")}
                </button>
              )}
            </div>
          </div>
        </form>
      </div>

      {verdict && (
        <Card className="p-5 sm:p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-1 border-b border-slate-200 dark:border-slate-800">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              {tr("Résultat de l'inspection", "Inspection Result")}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={resetInspector}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-bold cursor-pointer transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                {tr("Nouvelle inspection", "New inspection")}
              </button>
              <button
                type="button"
                onClick={() => setVerdict(null)}
                aria-label={tr("Fermer le résultat", "Close result")}
                title={tr("Fermer le résultat", "Close result")}
                className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
          {/* Top Verdict Banner */}
          <div
            className={`p-4 rounded-2xl border-2 flex flex-wrap items-center justify-between gap-3 ${
              isDangerous
                ? "bg-rose-50 dark:bg-rose-950/40 border-rose-300 dark:border-rose-700 text-rose-950 dark:text-rose-100"
                : verdict.risk_level === "moderate"
                ? "bg-amber-50 dark:bg-amber-950/40 border-amber-300 dark:border-amber-700 text-amber-950 dark:text-amber-100"
                : "bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-700 text-emerald-950 dark:text-emerald-100"
            }`}
          >
            <div className="flex items-start gap-3">
              {isDangerous ? (
                <ShieldAlert className="w-6 h-6 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
              ) : verdict.risk_level === "moderate" ? (
                <AlertTriangle className="w-6 h-6 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
              ) : (
                <ShieldCheck className="w-6 h-6 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <h2 ref={verdictHeading} tabIndex={-1} className="inspection-verdict-title">
                  {isDangerous
                    ? tr("ALERTE : Menace / Fraude détectée — Ne cliquez pas", "ALERT: Threat / Fraud detected — Do not click")
                    : verdict.risk_level === "moderate"
                    ? tr("VIGILANCE : Éléments suspects détectés", "CAUTION: Suspicious elements detected")
                    : verdict.sender_trust && (verdict.sender_trust.status === "verified_official" || verdict.sender_trust.status === "authenticated_domain")
                    ? tr("AUTHENTIQUE & SÛR : Aucun indice de fraude", "AUTHENTIC & SAFE: Verified sender, no fraud indicators")
                    : tr("FAIBLE RISQUE : Aucun indice de fraude détecté", "SAFE / LOW RISK: No fraud indicators detected")}
                </h2>
                <div className="text-xs font-semibold opacity-90">
                  {verdict.fraud_type_label} • {tr("Support :", "Surface:")} <strong className="uppercase">{verdict.channel_detected}</strong>
                </div>
              </div>
            </div>

            {verdict.attack_types && verdict.attack_types.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                {verdict.attack_types.map((atk) => (
                  <Badge key={atk.key} variant={atk.severity === "critical" ? "rose" : atk.severity === "high" ? "amber" : "indigo"}>
                    {atk.label}
                  </Badge>
                ))}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <RiskGauge score={verdict.risk_score} label={`${tr("Score risque", "Risk score")}: ${verdict.risk_level.toUpperCase()}`} />
            <div className="text-xs text-slate-500 dark:text-slate-400 space-y-1 text-end">
              <div>{tr("Conservation", "Storage")}: <strong>{verdict.stored ? tr("Enregistré", "Saved") : tr("Éphémère (privé)", "Ephemeral (private)")}</strong></div>
              <div>{tr("Confiance", "Confidence")}: <strong>{Math.round(verdict.confidence * 100)}%</strong></div>
            </div>
          </div>

          {/* Sender Verification Card (DNS MX/SPF/DMARC) */}
          {verdict.sender_trust && (
            <div
              className={`p-4 rounded-xl border space-y-2 ${
                verdict.sender_trust.status === "verified_official" || verdict.sender_trust.status === "authenticated_domain"
                  ? "bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800"
                  : verdict.sender_trust.status === "spoofed"
                  ? "bg-rose-50/70 dark:bg-rose-950/30 border-rose-200 dark:border-rose-800"
                  : "bg-amber-50/70 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-extrabold uppercase tracking-wide flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                  {tr("Vérification de l'émetteur", "Sender Authenticity Check")} —{" "}
                  <span className="font-mono lowercase">{verdict.sender_trust.sender_email}</span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant={verdict.sender_trust.mx_valid ? "emerald" : "slate"}>MX {verdict.sender_trust.mx_valid ? "✓" : "—"}</Badge>
                  <Badge variant={verdict.sender_trust.spf_present ? "emerald" : "slate"}>SPF {verdict.sender_trust.spf_present ? "✓" : "—"}</Badge>
                  <Badge variant={verdict.sender_trust.dmarc_present ? "emerald" : "slate"}>DMARC {verdict.sender_trust.dmarc_present ? "✓" : "—"}</Badge>
                </div>
              </div>
              <p className="text-xs text-slate-700 dark:text-slate-200">{verdict.sender_trust.summary}</p>
            </div>
          )}

          {/* OCR Extracted text preview when screenshot uploaded */}
          {verdict.extracted_text && (
            <details className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-900/40 p-3 text-xs">
              <summary className="cursor-pointer font-semibold text-slate-700 dark:text-slate-200">
                {tr("Texte lu sur la capture d'écran (OCR)", "Text read from screenshot (OCR)")}
              </summary>
              <pre className="mt-2 whitespace-pre-wrap font-mono text-[11px] text-slate-600 dark:text-slate-300">
                {verdict.extracted_text}
              </pre>
            </details>
          )}

          {/* Suspicious Fragments */}
          {verdict.suspicious_parts && verdict.suspicious_parts.length > 0 && (
            <div className="space-y-3">
              <div className="text-xs font-extrabold uppercase tracking-wider text-slate-700 dark:text-slate-200 flex items-center gap-2">
                <Crosshair className="w-4 h-4 text-rose-600 dark:text-rose-400" />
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
                        ? "bg-rose-50/70 dark:bg-rose-950/30 border-rose-200 dark:border-rose-800"
                        : part.severity === "high"
                        ? "bg-amber-50/70 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800"
                        : "bg-slate-50 dark:bg-slate-900/50 border-slate-200 dark:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-extrabold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
                        {part.zone === "form_field" && <ClipboardCheck className="w-3.5 h-3.5 text-teal-700 dark:text-teal-400" />}
                        {part.zone_label}
                      </span>
                      <Badge variant={part.severity === "critical" ? "rose" : part.severity === "high" ? "amber" : "slate"}>
                        {part.attack_type}
                      </Badge>
                    </div>
                    <div className="px-2.5 py-1.5 rounded-lg bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-700 font-mono text-xs text-rose-900 dark:text-rose-200 break-all">
                      {part.excerpt}
                    </div>
                    <p className="text-xs text-slate-700 dark:text-slate-300">{part.reason}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Extracted URLs & Phones */}
          {(verdict.extracted_urls?.length || verdict.phone_numbers?.length) ? (
            <div className="grid lg:grid-cols-2 gap-4">
              {verdict.extracted_urls && verdict.extracted_urls.length > 0 && (
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 space-y-2.5">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                    <Link2Off className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                    {tr("Liens détectés (format sécurisé)", "Detected URLs (defanged)")}
                  </div>
                  <div className="space-y-2">
                    {verdict.extracted_urls.map((u, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-700 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <code className="font-mono text-slate-800 dark:text-slate-200 break-all">{u.defanged}</code>
                          <Badge variant={u.risk_level === "critical" || u.risk_level === "high" ? "rose" : u.risk_level === "moderate" ? "amber" : "emerald"}>
                            {u.risk_level}
                          </Badge>
                        </div>
                        {u.flags.length > 0 && (
                          <div className="text-[11px] text-rose-700 dark:text-rose-300 font-medium">{u.flags.join(" • ")}</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {verdict.phone_numbers && verdict.phone_numbers.length > 0 && (
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 space-y-1.5">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                    <Phone className="w-4 h-4 text-slate-700 dark:text-slate-300" />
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

          {/* Immediate protection or safe confirmation steps */}
          <div className="p-4 rounded-xl bg-emerald-50/50 dark:bg-emerald-950/25 border border-emerald-200 dark:border-emerald-800 space-y-2">
            <h4 className="font-bold text-sm text-slate-900 dark:text-slate-100">
              {isSafe
                ? tr("Conduite à tenir", "Recommended Action")
                : tr("Mesures de protection immédiates", "Immediate protection steps")}
            </h4>
            <ul className="list-disc list-inside text-xs text-slate-800 dark:text-slate-200 space-y-1">
              {verdict.recommendations.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </div>

          <div className="space-y-3 pt-2 border-t border-slate-100 dark:border-slate-800">
            <div className="flex flex-wrap items-center gap-2">
              {!isSafe && (
                <button
                  type="button"
                  onClick={() => setAlreadyClicked(!alreadyClicked)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-950 text-xs font-semibold cursor-pointer"
                >
                  <AlertTriangle className="w-4 h-4" />
                  {tr("J'ai déjà cliqué / saisi des infos — Plan d'urgence", "I already clicked / submitted — Emergency plan")}
                </button>
              )}

              <Link
                href={`/tutor?lesson=${encodeURIComponent(verdict.tutor_lesson_id || "lesson-phishing-01")}`}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-50 dark:bg-teal-950/50 hover:bg-teal-100 text-[#0f766e] dark:text-teal-300 text-xs font-semibold"
              >
                <GraduationCap className="w-4 h-4" /> {tr("Cours Tuteur adapté", "Relevant Tutor lesson")}
              </Link>
            </div>

            {!isSafe ? (
              <div className="flex flex-wrap items-center gap-2 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 rounded-xl p-3">
                <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                  {tr("Signaler cet incident à :", "Report this incident to:")}
                </span>
                <select
                  value={selectedRecipient}
                  onChange={(e) => setSelectedRecipient(e.target.value)}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs font-medium text-slate-800 dark:text-slate-100"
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
            ) : (
              <details className="text-xs text-slate-500 dark:text-slate-400">
                <summary className="cursor-pointer font-semibold hover:text-slate-700 dark:hover:text-slate-200">
                  {tr("Signaler quand même un doute aux autorités", "Still want to report something suspicious?")}
                </summary>
                <div className="mt-2 flex flex-wrap items-center gap-2 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 rounded-xl p-3">
                  <select
                    value={selectedRecipient}
                    onChange={(e) => setSelectedRecipient(e.target.value)}
                    className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs font-medium text-slate-800 dark:text-slate-100"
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
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#0f1722] dark:bg-teal-500 text-white dark:text-slate-950 text-xs font-semibold cursor-pointer"
                  >
                    <Send className="w-3.5 h-3.5" /> {tr("Préparer le signalement", "Prepare report draft")}
                  </button>
                  {createdReportId && (
                    <Link
                      href="/reports"
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold"
                    >
                      {tr("Finaliser dans Signalements", "Finalize in Reports")} <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  )}
                </div>
              </details>
            )}
          </div>

          {alreadyClicked && (
            <div className="p-4 rounded-2xl bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-sm text-rose-950 dark:text-rose-100">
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
                          : "bg-white dark:bg-slate-900 text-rose-900 dark:text-rose-200 border-rose-200 dark:border-rose-800"
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-1.5 pt-1">
                {playbookSteps.map((s, i) => (
                  <p key={i} className="text-xs text-rose-950 dark:text-rose-100 font-medium">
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
