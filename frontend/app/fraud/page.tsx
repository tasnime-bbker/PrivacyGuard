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
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card, ConsentSwitch, RiskGauge, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

type FraudChannelKind = "text" | "sms" | "eml" | "msg" | "messaging" | "url" | "screenshot";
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
}> = [
  {
    id: "sms_delivery",
    labelFr: "SMS Colis / Douane",
    labelEn: "SMS Parcel / Customs",
    kind: "sms",
    content:
      "URGENT Poste Tunisienne: Votre colis TN-84920 est bloqué en douane. Payez 3,5 TND sous 24h et validez votre carte sur http://p0ste-tn-verif.xyz/login",
  },
  {
    id: "eml_spoof",
    labelFr: "Email .eml usurpé",
    labelEn: "Spoofed .eml email",
    kind: "eml",
    content:
      "From: \"BIAT Sécurité\" <alerte@support-client-info.top>\n" +
      "Reply-To: verify@secure-biat-update.xyz\n" +
      "Authentication-Results: mx.example; spf=fail; dkim=fail; dmarc=fail\n" +
      "Subject: URGENT : Compte suspendu — confirmez votre code OTP sous 24h\n" +
      "Content-Type: text/html; charset=utf-8\n\n" +
      "<p>Votre accès sera désactivé. Confirmez via <a href=\"http://b1at-verif.xyz/otp\">https://www.biat.com.tn/securite</a>.</p>",
  },
  {
    id: "whatsapp_d17",
    labelFr: "WhatsApp / D17",
    labelEn: "WhatsApp / D17 trap",
    kind: "messaging",
    content:
      "Bonjour, j'achète votre article sur Tayara. Pour recevoir le paiement sur D17 / Flouci immédiatement, ouvrez ce lien https://bit.ly/3xRecevoirD17 et scannez ce QR code avec votre code PIN.",
  },
  {
    id: "bec_ceo",
    labelFr: "Fraude au président (BEC)",
    labelEn: "CEO / BEC Fraud",
    kind: "text",
    content:
      "Bonjour, je suis en réunion confidentielle, ne m'appelez pas. Achetez 4 cartes cadeaux de 150 TND en urgence ou effectuez un virement sur ce nouveau RIB avant 16h. Merci — Le Directeur.",
  },
  {
    id: "extortion",
    labelFr: "Chantage / Extorsion",
    labelEn: "Extortion / Blackmail",
    kind: "text",
    content:
      "Votre webcam a enregistré une vidéo intime. Si vous ne versez pas 900 USD en bitcoin (BTC) sous 48h, je vais diffuser à vos contacts.",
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
  const [inputKind, setInputKind] = useState<FraudChannelKind>("sms");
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
      if (screenshotPreview) {
        URL.revokeObjectURL(screenshotPreview);
      }
    };
  }, [screenshotPreview]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.name.endsWith(".eml") || file.name.endsWith(".msg") || file.name.endsWith(".txt")) {
      if (screenshotPreview) {
        URL.revokeObjectURL(screenshotPreview);
        setScreenshotPreview(null);
      }
      const nextKind: FraudChannelKind = file.name.endsWith(".msg")
        ? "msg"
        : file.name.endsWith(".eml")
        ? "eml"
        : "text";
      setInputKind(nextKind);
      const text = await file.text();
      setContent(text.slice(0, 20000));
      pushToast(
        tr(`Fichier ${file.name} chargé pour analyse forensique`, `File ${file.name} loaded for forensic inspection`),
        "info"
      );
    } else if (file.type.startsWith("image/")) {
      if (screenshotPreview) {
        URL.revokeObjectURL(screenshotPreview);
      }
      setScreenshotPreview(URL.createObjectURL(file));
      setInputKind("screenshot");
      setContent("");
      pushToast(
        tr(
          "Capture chargée localement : copiez ou saisissez le texte/lien visible sur l'image pour l'analyser fidèlement.",
          "Screenshot loaded locally: type or paste the visible text/link from the image for accurate analysis."
        ),
        "info"
      );
    }
  };

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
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
          "Verdict calculé en isolation (aucun lien visité)",
          "Verdict computed safely (zero links visited)"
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
    { id: "sms", label: "SMS" },
    { id: "eml", label: "Email (.eml)" },
    { id: "msg", label: "Email (.msg)" },
    { id: "messaging", label: tr("WhatsApp / Réseaux", "WhatsApp / Social") },
    { id: "url", label: tr("Lien / QR", "Link / QR") },
    { id: "screenshot", label: tr("Capture", "Screenshot") },
    { id: "text", label: tr("Texte libre", "Plain text") },
  ];

  const playbookSteps =
    verdict?.emergency_playbooks?.[emergencyKey] || verdict?.already_clicked_steps || [];

  const isDangerous = verdict && (verdict.risk_level === "critical" || verdict.risk_level === "high");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <ShieldAlert className="w-6 h-6 text-rose-600" />
            {tr("Inspecteur de Fraude & Protection Utilisateur", "Fraud Inspector & User Protection")}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            {tr(
              "Détectez arnaques SMS, emails (.eml/.msg/HTML), WhatsApp, D17/Flouci, fraude au président, chantage et liens piégés sans jamais ouvrir aucun lien.",
              "Detect SMS smishing, emails (.eml/.msg/HTML), WhatsApp, payment scams, BEC fraud, extortion, and malicious links without ever opening a link."
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="emerald">
            <Link2Off className="w-3.5 h-3.5" /> {tr("Liens neutralisés (hxxp)", "Links defanged (hxxp)")}
          </Badge>
          <Badge variant="slate">
            <Lock className="w-3.5 h-3.5" /> {tr("Zéro ouverture navigateur", "Zero browser navigation")}
          </Badge>
        </div>
      </div>

      {/* Quick multi-channel examples */}
      <div className="space-y-2">
        <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
          {tr("Tester un scénario réel en 1 clic :", "Try a real-world scenario in 1 click:")}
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
              }}
              className="px-3 py-1.5 rounded-xl text-xs font-medium bg-white border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/40 text-slate-700 cursor-pointer"
            >
              {tr(ex.labelFr, ex.labelEn)}
            </button>
          ))}
        </div>
      </div>

      <Card className="p-6 space-y-4">
        <form onSubmit={analyze} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {channelTabs.map((k) => (
                <button
                  key={k.id}
                  type="button"
                  onClick={() => setInputKind(k.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold border cursor-pointer ${
                    inputKind === k.id
                      ? "bg-slate-900 text-white border-slate-900"
                      : "bg-white text-slate-600 border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {k.label}
                </button>
              ))}
            </div>

            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-slate-50 hover:bg-slate-100 text-xs font-semibold cursor-pointer">
              <Upload className="w-3.5 h-3.5" /> {tr("Importer .eml / .msg / image", "Upload .eml / .msg / image")}
              <input type="file" accept=".eml,.msg,.txt,image/*" onChange={handleFileUpload} className="hidden" />
            </label>
          </div>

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
                  <ImageIcon className="w-4 h-4 text-indigo-600" />
                  {tr("Aperçu local uniquement (aucune image envoyée)", "Local preview only (no image uploaded)")}
                </div>
                <p>
                  {tr(
                    "Recopiez ou collez dans le champ ci-dessous le texte du message, l'adresse expéditeur ou le lien visible sur la capture.",
                    "Paste or type the visible message text, sender address, or URL from the screenshot below."
                  )}
                </p>
              </div>
            </div>
          )}

          <textarea
            rows={6}
            required
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-slate-50 font-mono"
            placeholder={tr(
              "Collez ici le SMS, les en-têtes/contenu d'un email, le message WhatsApp, ou un lien suspect...",
              "Paste suspicious SMS, email headers/body, WhatsApp message, or URL here..."
            )}
          />

          <div className="grid md:grid-cols-2 gap-3">
            <ConsentSwitch
              checked={doNotKeep}
              onChange={setDoNotKeep}
              label={tr("Mode « Ne pas conserver »", "'Do not keep' privacy mode")}
              description={tr(
                "Si activé, rien n'est enregistré en base de données.",
                "When enabled, neither content nor verdict is persisted."
              )}
            />
            <ConsentSwitch
              checked={useAi}
              onChange={setUseAi}
              label={tr("Analyse IA hybride locale", "Local hybrid AI analysis")}
              description={tr(
                "Enrichit la détection sur les arnaques subtiles avec masquage préalable des données personnelles.",
                "Enriches detection on subtle scams after masking personal identifiers locally."
              )}
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold cursor-pointer"
          >
            {loading
              ? tr("Analyse forensique en cours...", "Running forensic analysis...")
              : tr("Analyser le message en sécurité", "Analyze message safely")}
          </button>
        </form>
      </Card>

      {verdict && (
        <Card className="p-6 space-y-5">
          {/* Immediate User Protection Verdict Banner */}
          <div
            className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-3 ${
              isDangerous
                ? "bg-rose-50 border-rose-200 text-rose-950"
                : verdict.risk_level === "moderate"
                ? "bg-amber-50 border-amber-200 text-amber-950"
                : "bg-emerald-50 border-emerald-200 text-emerald-950"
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
              <div className="space-y-0.5">
                <div className="font-extrabold text-sm sm:text-base">
                  {isDangerous
                    ? tr("DANGER : Ne cliquez pas et ne répondez pas", "DANGER: Do not click or reply")
                    : verdict.risk_level === "moderate"
                    ? tr("VIGILANCE : Plusieurs signaux suspects détectés", "CAUTION: Several suspicious indicators found")
                    : tr("AUCUN SIGNAL CRITIQUE : Message a priori sain", "NO CRITICAL SIGNAL: Message appears safe")}
                </div>
                <div className="text-xs font-medium opacity-90">
                  {verdict.fraud_type_label} • {tr("Canal :", "Channel:")} <strong className="uppercase">{verdict.channel_detected}</strong>
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={verdict.analysis_engine.startsWith("hybrid_ai") ? "indigo" : "slate"}>
                <Sparkles className="w-3 h-3" /> {verdict.analysis_engine}
              </Badge>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <RiskGauge score={verdict.risk_score} label={`${tr("Score risque", "Risk level")}: ${verdict.risk_level.toUpperCase()}`} />
            <div className="text-xs text-slate-500 space-y-1 text-end">
              <div>
                {tr("Stocké en base", "Stored in DB")}:{" "}
                <strong>{verdict.stored ? tr("Oui", "Yes") : tr("Non (do_not_keep)", "No (do_not_keep)")}</strong>
              </div>
              <div>
                {tr("Ouverture liens navigateur", "Browser links opened")}:{" "}
                <strong>{String(verdict.browser_links_opened)}</strong>
              </div>
              <div>
                {tr("Confiance", "Confidence")}: <strong>{Math.round(verdict.confidence * 100)}%</strong>
              </div>
            </div>
          </div>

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
                          <Badge
                            variant={
                              u.risk_level === "critical" || u.risk_level === "high"
                                ? "rose"
                                : u.risk_level === "moderate"
                                ? "amber"
                                : "emerald"
                            }
                          >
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
                    <MailCheck className="w-4 h-4 text-indigo-600" />
                    {tr("Inspection technique de l'e-mail", "Email technical forensics")}
                  </div>
                  <div className="text-xs space-y-1 text-slate-700">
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
                    {tr("Numéros repérés dans le message", "Phone numbers spotted")}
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
              <h4 className="font-bold text-sm text-slate-900">{tr("Protégez-vous maintenant", "Protect yourself now")}</h4>
              <ul className="list-disc list-inside text-xs text-slate-800 space-y-1">
                {verdict.recommendations.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          </div>

          {/* Interactive Actions: Emergency Playbooks + Multi-recipient Assisted Report + Tutor */}
          <div className="space-y-3 pt-2 border-t border-slate-100">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setAlreadyClicked(!alreadyClicked)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-950 text-xs font-semibold cursor-pointer"
              >
                <AlertTriangle className="w-4 h-4" />
                {tr("J'ai déjà cliqué ou répondu — Plan d'urgence", "I already clicked or replied — Emergency plan")}
              </button>

              <Link
                href={`/tutor?lesson=${encodeURIComponent(verdict.tutor_lesson_id || "lesson-phishing-01")}`}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-800 text-xs font-semibold"
              >
                <GraduationCap className="w-4 h-4" /> {tr("Cours Tuteur adapté", "Relevant Tutor lesson")}
              </Link>
            </div>

            {/* Recipient selector + Assisted Report Creation */}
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
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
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
