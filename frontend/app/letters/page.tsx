"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  FileText,
  Mail,
  Copy,
  Download,
  Clock,
  RefreshCw,
  CheckCircle2,
  ExternalLink,
  AlertTriangle,
  ArrowRight,
  Globe,
  FolderLock,
  Pencil,
  Trash2,
  Save,
  X,
} from "lucide-react";
import { apiFetch, LegalLetter } from "@/lib/api-client";
import { api } from "../../src/api";
import type { ExposureFinding } from "../../src/api/types";
import { Badge, Card, useConfirm, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

interface ControllerMatch {
  domain: string;
  controller_name: string;
  dpo_email: string;
  whitelisted: boolean;
  verified_on: string;
}

interface RecheckResult {
  id: string;
  recheck_status: string;
  last_rechecked_at: string;
  source_url: string;
  is_fixture: boolean;
  http_status: number | null;
  concerned_excerpt: string;
  matched_snippet: string;
  highlight_terms: string[];
}

const SOCIAL_PORTALS: Record<string, { label: string; legalEntity: string; portalUrl: string }> = {
  "facebook.com": {
    label: "Facebook / Meta",
    legalEntity: "Meta Platforms Ireland Limited (Facebook)",
    portalUrl: "https://www.facebook.com/help/contact/540977946302970",
  },
  "instagram.com": {
    label: "Instagram / Meta",
    legalEntity: "Meta Platforms Ireland Limited (Instagram)",
    portalUrl: "https://help.instagram.com/contact/1845713985721890",
  },
  "linkedin.com": {
    label: "LinkedIn",
    legalEntity: "LinkedIn Ireland Unlimited Company (DPO)",
    portalUrl: "https://www.linkedin.com/help/linkedin/ask/TSO-DPO",
  },
};

function findSocialPortal(host: string) {
  const clean = host.toLowerCase().replace(/^www\./, "");
  for (const key of Object.keys(SOCIAL_PORTALS)) {
    if (clean === key || clean.endsWith(`.${key}`)) {
      return SOCIAL_PORTALS[key];
    }
  }
  return null;
}

function buildTargetFragmentUrl(url: string, fallbackTerm?: string): string {
  if (!url) return "";
  const clean = url.split("#")[0];
  const slug = clean.split("/").filter(Boolean).pop() || "";
  const term = (fallbackTerm || slug.replace(/[-_]+/g, " ")).trim();
  if (term.length >= 3) {
    return `${clean}#:~:text=${encodeURIComponent(term)}`;
  }
  return clean;
}

function extractHostname(rawUrl: string): string {
  try {
    return new URL(rawUrl).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

function LettersPage() {
  const router = useRouter();
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const confirm = useConfirm();
  const [letters, setLetters] = useState<LegalLetter[]>([]);
  const [controllers, setControllers] = useState<ControllerMatch[]>([]);
  const [sessionFindings, setSessionFindings] = useState<ExposureFinding[]>([]);
  const [recheckMap, setRecheckMap] = useState<Record<string, RecheckResult>>({});

  const [reqType, setReqType] = useState("erasure_art17");
  const [lang, setLang] = useState("fr");
  const [controllerName, setControllerName] = useState("");
  const [controllerEmail, setControllerEmail] = useState("");
  const [controllerValidated, setControllerValidated] = useState(true);
  const [sourceUrl, setSourceUrl] = useState("");
  const [reason, setReason] = useState(
    "Mes données personnelles sont publiées sur cette page sans mon consentement. Je demande leur suppression / rectification."
  );
  const [fromSearchLabel, setFromSearchLabel] = useState("");
  const [confirmSendMap, setConfirmSendMap] = useState<Record<string, boolean>>({});
  const [quickEmailMap, setQuickEmailMap] = useState<Record<string, string>>({});

  // Inline editing state for un-sent letters (draft / ready)
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editControllerName, setEditControllerName] = useState("");
  const [editControllerEmail, setEditControllerEmail] = useState("");
  const [editSourceUrl, setEditSourceUrl] = useState("");
  const [editBody, setEditBody] = useState("");

  const loadAll = async () => {
    try {
      const [lRes, cRes] = await Promise.all([
        apiFetch<LegalLetter[]>("/api/v1/letters"),
        apiFetch<{ matches: ControllerMatch[] }>("/api/v1/letters/controllers"),
      ]);
      setLetters(lRes);
      setControllers(cRes.matches);
    } catch {
      // unauthenticated or offline
    }
  };

  useEffect(() => {
    void loadAll();

    api
      .getResultsPage()
      .then((res) => {
        if (res.findings?.length) {
          setSessionFindings(res.findings.slice(0, 6));
        }
      })
      .catch(() => {});

    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const qUrl = sp.get("url") || "";
      const qDomain = sp.get("domain") || extractHostname(qUrl);
      const qTitle = sp.get("title") || "";
      if (qUrl || qDomain) {
        if (qUrl) setSourceUrl(qUrl);
        if (qDomain) {
          const cleanHost = qDomain.replace(/^www\./, "");
          const social = findSocialPortal(cleanHost);
          setControllerName(social ? social.legalEntity : cleanHost);
          setControllerEmail("");
        }
        setFromSearchLabel(qTitle || qDomain || qUrl);
      }
    }
  }, []);

  const currentDomain = useMemo(() => {
    return extractHostname(sourceUrl) || controllerName.trim().toLowerCase().replace(/\s+/g, "");
  }, [sourceUrl, controllerName]);

  const socialPortal = useMemo(() => findSocialPortal(currentDomain), [currentDomain]);

  const emailSuggestions = useMemo(() => {
    if (!currentDomain || !currentDomain.includes(".") || socialPortal) return [];
    const base = currentDomain.replace(/^www\./, "");
    return [`dpo@${base}`, `privacy@${base}`, `contact@${base}`];
  }, [currentDomain, socialPortal]);

  const pickSearchFinding = (f: ExposureFinding) => {
    const cleanHost = (f.domain || extractHostname(f.url)).replace(/^www\./, "");
    const social = findSocialPortal(cleanHost);
    setSourceUrl(f.url);
    setControllerName(social ? social.legalEntity : cleanHost || f.title || "Site web");
    setControllerEmail("");
    setFromSearchLabel(f.title || cleanHost || f.url);
  };

  const generateLetter = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!controllerName.trim() || !sourceUrl.trim()) {
      pushToast(
        tr("Indiquez le nom du site/responsable et l'URL concernée.", "Provide the site/controller name and target URL."),
        "error"
      );
      return;
    }
    try {
      await apiFetch("/api/v1/letters/generate", {
        method: "POST",
        body: JSON.stringify({
          finding_id: "",
          request_type: reqType,
          language: lang,
          controller_name: controllerName.trim(),
          controller_email: controllerEmail.trim(),
          controller_validated: controllerValidated,
          source_url: sourceUrl.trim(),
          bounded_reason: reason.trim(),
          evidence_hash: "",
        }),
      });
      pushToast(
        tr("Lettre prête — vous pouvez encore la modifier ou la supprimer avant envoi.", "Letter prepared — you can still edit or delete it before sending."),
        "success"
      );
      await loadAll();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      pushToast(msg || tr("Erreur lors de la préparation de la lettre", "Failed to prepare letter"), "error");
    }
  };

  const startEdit = (l: LegalLetter) => {
    setEditingId(l.id);
    setEditSubject(l.subject);
    setEditControllerName(l.controller_name);
    setEditControllerEmail(l.controller_email || "");
    setEditSourceUrl(l.source_url || "");
    setEditBody(l.body_text);
  };

  const saveEdit = async (id: string) => {
    try {
      await apiFetch(`/api/v1/letters/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          subject: editSubject,
          controller_name: editControllerName,
          controller_email: editControllerEmail,
          source_url: editSourceUrl,
          body_text: editBody,
        }),
      });
      setEditingId(null);
      pushToast(tr("Lettre RGPD modifiée", "GDPR letter updated"), "success");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Modification impossible", "Update failed"), "error");
    }
  };

  const deleteDraft = async (id: string) => {
    const ok = await confirm({
      title: tr("Supprimer le brouillon", "Delete Draft"),
      message: tr("Supprimer ce brouillon de lettre RGPD ?", "Delete this GDPR letter draft?"),
      confirmLabel: tr("Supprimer", "Delete"),
      tone: "danger",
    });
    if (!ok) return;
    try {
      await apiFetch(`/api/v1/letters/${id}`, { method: "DELETE" });
      if (editingId === id) setEditingId(null);
      pushToast(tr("Lettre RGPD supprimée", "GDPR letter deleted"), "info");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Suppression impossible", "Deletion failed"), "error");
    }
  };

  const formatLetterStatus = (status: string) => {
    switch (status) {
      case "draft":
        return tr("Brouillon", "Draft");
      case "ready":
        return tr("Prêt à envoyer", "Ready to send");
      case "sent":
        return tr("Envoyée (suivi 30j)", "Sent (30d tracking)");
      case "escalated":
        return tr("Escaladée aux organismes", "Escalated to authority");
      case "resolved":
        return tr("Résolue", "Resolved");
      default:
        return status;
    }
  };

  const formatRecheckStatus = (status: string) => {
    switch (status) {
      case "pending":
        return tr("Non vérifié", "Not checked");
      case "still_indexed_monitor":
        return tr("Toujours en ligne", "Still online");
      case "not_found_on_page":
        return tr("Absent de la page", "Not found on page");
      case "removed_verified":
        return tr("Suppression confirmée", "Removal verified");
      case "unreachable_source":
        return tr("Site inaccessible", "Source unreachable");
      default:
        return status;
    }
  };

  const sendLetter = async (
    id: string,
    channel: "copy" | "download" | "email" | "gmail",
    bodyText: string,
    subject: string,
    recipientEmail?: string,
    storedEmail?: string
  ) => {
    const confirmed = Boolean(confirmSendMap[id]);
    if (!confirmed) {
      pushToast(
        tr("Cochez la confirmation d'envoi avant de continuer", "Check send confirmation before continuing"),
        "error"
      );
      return;
    }
    const cleanRecipient = (recipientEmail || "").trim();
    if ((channel === "email" || channel === "gmail") && !cleanRecipient) {
      pushToast(
        tr("Saisissez l'adresse e-mail du destinataire avant d'envoyer.", "Enter the recipient's email address before sending."),
        "error"
      );
      return;
    }
    try {
      if ((channel === "email" || channel === "gmail") && cleanRecipient && cleanRecipient !== (storedEmail || "").trim()) {
        await apiFetch(`/api/v1/letters/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ controller_email: cleanRecipient }),
        });
      }
      await apiFetch(`/api/v1/letters/${id}/send`, {
        method: "POST",
        body: JSON.stringify({ channel: channel === "gmail" ? "email" : channel, confirm_send: true }),
      });
      if (channel === "copy") {
        navigator.clipboard.writeText(`${subject}\n\n${bodyText}`);
        pushToast(tr("Lettre copiée et délai de 30 jours démarré", "Letter copied and 30-day deadline started"), "success");
      } else if (channel === "download") {
        const blob = new Blob([`${subject}\n\n${bodyText}`], { type: "text/plain;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `demande-rgpd-${id.slice(0, 8)}.txt`;
        a.click();
        pushToast(tr("Lettre téléchargée (.txt) et délai de 30 jours démarré", "Letter downloaded (.txt) and 30-day deadline started"), "success");
      } else if (channel === "gmail") {
        const gmailUrl = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(cleanRecipient)}&su=${encodeURIComponent(subject)}&body=${encodeURIComponent(bodyText)}`;
        window.open(gmailUrl, "_blank", "noopener,noreferrer");
        pushToast(tr("Brouillon Gmail ouvert et suivi de 30 jours démarré", "Gmail compose opened and 30-day tracking started"), "success");
      } else {
        const mailtoHref = `mailto:${encodeURIComponent(cleanRecipient)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(bodyText)}`;
        window.location.href = mailtoHref;
        pushToast(tr("Client email ouvert vers le destinataire et suivi 30j démarré", "Mail client opened to recipient and 30d tracking started"), "success");
      }
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur lors de l'envoi", "Send failed"), "error");
    }
  };

  const simulateOverdue = async (id: string) => {
    await apiFetch(`/api/v1/letters/${id}/simulate-clock`, {
      method: "POST",
      body: JSON.stringify({ days_elapsed: 31 }),
    });
    pushToast(tr("Délai légal de 30 jours expiré : vous pouvez maintenant saisir un organisme officiel.", "30-day deadline expired: you can now escalate to an official authority."), "info");
    await loadAll();
  };

  const triggerRecheck = async (l: LegalLetter) => {
    const rawUrl = l.source_url || "";
    const openUrl = buildTargetFragmentUrl(rawUrl);
    if (openUrl) {
      window.open(openUrl, "_blank", "noopener,noreferrer");
    }
    try {
      const res = await apiFetch<RecheckResult>(`/api/v1/letters/${l.id}/recheck`, { method: "POST" });
      setRecheckMap((prev) => ({ ...prev, [l.id]: res }));
      pushToast(`${tr("Vérification sur site", "Source check")}: ${formatRecheckStatus(res.recheck_status)}`, "info");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur de vérification", "Check failed"), "error");
    }
  };

  const escalateToReport = async (l: LegalLetter) => {
    if (!l.overdue && l.status !== "escalated") return;
    try {
      if (l.status !== "escalated") {
        await apiFetch(`/api/v1/letters/${l.id}/status`, {
          method: "POST",
          body: JSON.stringify({ status: "escalated" }),
        });
      }
      const params = new URLSearchParams({
        fromLetter: l.id,
        controller: l.controller_name || "",
        url: l.source_url || "",
        hash: l.evidence_hash || "",
        sentAt: l.sent_at ? l.sent_at.slice(0, 10) : "",
        deadlineAt: l.deadline_at ? l.deadline_at.slice(0, 10) : "",
      });
      router.push(`/reports?${params.toString()}`);
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur lors de l'escalade", "Escalation failed"), "error");
    }
  };

  const directReportHref = useMemo(() => {
    const params = new URLSearchParams();
    const latest = letters[0];
    const targetUrl = sourceUrl.trim() || latest?.source_url || "";
    const targetController = controllerName.trim() || latest?.controller_name || "";
    if (latest?.id) params.set("fromLetter", latest.id);
    if (targetController) params.set("controller", targetController);
    if (targetUrl) params.set("url", targetUrl);
    if (reason.trim()) params.set("reason", reason.trim());
    if (latest?.sent_at) params.set("sentAt", latest.sent_at.slice(0, 10));
    if (latest?.deadline_at) params.set("deadlineAt", latest.deadline_at.slice(0, 10));
    const qs = params.toString();
    return qs ? `/reports?${qs}` : "/reports";
  }, [letters, sourceUrl, controllerName, reason]);

  return (
    <div className="space-y-8 pb-6">
      <div className="space-y-2">
        <h1 className="check-title flex items-center gap-3">
          <FileText className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
          {tr("Lettres RGPD & Suivi des Délais", "GDPR Letters & Deadline Tracker")}
        </h1>
        <p className="check-intro !mb-0 max-w-2xl">
          {tr(
            "1. Contactez directement le responsable du site ou le DPO du réseau social pour supprimer ou rectifier vos données. 2. Sans réponse après 30 jours, escaladez vers les organismes officiels.",
            "1. Contact the website owner or social platform DPO directly to erase or rectify your data. 2. If unanswered after 30 days, escalate to official authorities."
          )}
        </p>
      </div>

      {fromSearchLabel ? (
        <div className="rounded-2xl border border-teal-200 bg-teal-50/70 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-xs">
            <Globe className="w-4 h-4 text-[#0f766e] shrink-0" />
            <span>
              <strong>{tr("Page sélectionnée depuis votre recherche :", "Selected from your search:")}</strong>{" "}
              <span className="text-slate-700 break-all">{fromSearchLabel}</span>
            </span>
          </div>
          <Link href="/results" className="text-xs font-bold text-[#0f766e] hover:underline inline-flex items-center gap-1">
            {tr("Changer de résultat", "Pick another result")} <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      ) : sessionFindings.length > 0 ? (
        <Card className="p-5 sm:p-6 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bold text-sm text-slate-900 m-0">
              {tr("Vos résultats de recherche récents", "Your recent search results")}
            </h2>
            <Link href="/results" className="text-xs font-semibold text-[#0f766e] hover:underline inline-flex items-center gap-1">
              {tr("Tout voir dans Résultats", "View all in Results")} <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          <div className="grid md:grid-cols-3 gap-3">
            {sessionFindings.slice(0, 3).map((f) => (
              <button
                key={f.url}
                type="button"
                onClick={() => pickSearchFinding(f)}
                className={`text-start p-3.5 rounded-xl border transition-all cursor-pointer ${
                  sourceUrl === f.url
                    ? "border-[#0f766e] bg-teal-50/70 ring-2 ring-teal-500/20"
                    : "border-slate-200 hover:border-[#0f766e] bg-white"
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-semibold text-xs text-slate-900 truncate">{f.domain || extractHostname(f.url)}</span>
                  <Badge variant={f.exactMatch ? "rose" : "amber"}>{f.exactMatch ? tr("Exact", "Exact") : f.searchedType}</Badge>
                </div>
                <p className="text-xs text-slate-600 line-clamp-2 m-0">{f.title || f.snippet || f.url}</p>
              </button>
            ))}
          </div>
        </Card>
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-slate-50/80 p-4 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-700">
          <span>
            {tr(
              "Vous pouvez sélectionner une page détectée directement depuis vos résultats Self-Search, ou renseigner l'URL et le contact du responsable ci-dessous.",
              "Select a detected page directly from your Self-Search results, or enter the website URL and recipient contact below."
            )}
          </span>
          <Link
            href="/results"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0f766e] text-white font-bold shrink-0"
          >
            {tr("Voir mes résultats", "Go to Results")} <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      <Card className="p-6 sm:p-7 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-bold text-lg text-slate-900 m-0">
            {tr("Contacter le responsable du site / de la plateforme", "Contact website / platform controller")}
          </h2>
          <Badge variant="emerald">{tr("Délai légal : 30 jours", "Legal deadline: 30 days")}</Badge>
        </div>

        <form onSubmit={generateLetter} className="space-y-5">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("Demande souhaitée", "Request type")}</label>
              <select
                value={reqType}
                onChange={(e) => setReqType(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="erasure_art17">{tr("Suppression des données (Effacement)", "Erase personal data (Art. 17)")}</option>
                <option value="rectification_art16">{tr("Modification / Rectification (Art. 16)", "Modify / Rectify data (Art. 16)")}</option>
                <option value="objection_art21">{tr("Opposition à la publication (Art. 21)", "Object to publication (Art. 21)")}</option>
                <option value="access_art15">{tr("Copie des données détenues (Art. 15)", "Access my data (Art. 15)")}</option>
                <option value="delisting">{tr("Déréférencement moteur (Google/Bing)", "Search engine delisting")}</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("Langue de la lettre", "Letter language")}</label>
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="fr">Français</option>
                <option value="en">English</option>
                <option value="ar">العربية</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("Responsable / Plateforme destinataire", "Controller / Platform name")}</label>
              <input
                type="text"
                required
                placeholder="ex: example.com ou Meta Platforms"
                value={controllerName}
                onChange={(e) => setControllerName(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">
                {tr("Email du responsable (vérifié dans mentions légales)", "Controller email (check Privacy Policy)")}
              </label>
              <input
                type="email"
                placeholder={socialPortal ? tr("Optionnel (voir portail ci-dessous)", "Optional (use official portal)") : "ex: contact@site.com"}
                value={controllerEmail}
                onChange={(e) => setControllerEmail(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
              />
            </div>
          </div>

          {socialPortal && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs text-amber-950">
              <span>
                {tr(
                  `Note RGPD : Pour ${socialPortal.label}, une adresse générique comme dpo@facebook.com n'existe pas comme boîte de réception publique. Pour exercer vos droits auprès du réseau social, passez par son formulaire officiel DPO (ou saisissez l'email d'un administrateur tiers si la page est gérée par une entreprise).`,
                  `GDPR note: For ${socialPortal.label}, generic addresses like dpo@facebook.com are not public DPO inboxes. Submit your request via their official DPO web form (or enter a third-party admin email if targeting an external business page).`
                )}
              </span>
              <a
                href={socialPortal.portalUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-900 text-white font-bold shrink-0 hover:opacity-90"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                {tr(`Portail RGPD ${socialPortal.label}`, `${socialPortal.label} Privacy Portal`)}
              </a>
            </div>
          )}

          {(emailSuggestions.length > 0 || controllers.length > 0) && (
            <div className="flex flex-wrap items-center gap-2 text-xs bg-slate-50 p-3.5 rounded-xl border border-slate-200">
              {emailSuggestions.length > 0 && (
                <>
                  <span className="font-semibold text-slate-700 inline-flex items-center gap-1">
                    <Mail className="w-3.5 h-3.5 text-[#0f766e]" />
                    {tr("Suggestions à vérifier (mentions légales) :", "Unverified heuristics (check site Legal Notice):")}
                  </span>
                  {emailSuggestions.map((suggested) => (
                    <button
                      key={suggested}
                      type="button"
                      onClick={() => {
                        setControllerEmail(suggested);
                        setControllerValidated(true);
                      }}
                      className={`px-2.5 py-1 rounded-lg border text-xs cursor-pointer transition-colors ${
                        controllerEmail === suggested
                          ? "bg-[#0f766e] text-white border-[#0f766e]"
                          : "bg-white border-slate-300 hover:border-[#0f766e] text-slate-700"
                      }`}
                    >
                      {suggested}
                    </button>
                  ))}
                </>
              )}
              {controllers.slice(0, 3).map((c) => (
                <button
                  key={c.dpo_email}
                  type="button"
                  onClick={() => {
                    setControllerName(c.controller_name);
                    setControllerEmail(c.dpo_email);
                    setControllerValidated(true);
                  }}
                  className="px-2.5 py-1 rounded-lg bg-white border border-slate-300 hover:border-[#0f766e] text-slate-700 cursor-pointer"
                >
                  {c.controller_name}
                </button>
              ))}
            </div>
          )}

          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("URL de la page ou du profil publié", "Published page / profile URL")}</label>
              <input
                type="url"
                required
                placeholder="https://..."
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("Précision (ce qui doit être supprimé ou modifié)", "Details (what should be erased or modified)")}</label>
              <input
                type="text"
                maxLength={280}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={controllerValidated}
                onChange={(e) => setControllerValidated(e.target.checked)}
              />
              {tr("Je confirme ce destinataire avant rédaction", "I confirm this recipient before drafting")}
            </label>
            <button
              type="submit"
              className="px-5 py-2.5 rounded-xl bg-[#0f766e] hover:bg-teal-800 text-white text-sm font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722] cursor-pointer transition-all"
            >
              {tr("Préparer ma lettre RGPD", "Prepare GDPR letter")}
            </button>
          </div>
        </form>
      </Card>

      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-bold text-lg text-slate-900 m-0">
            {tr("Mes demandes & Suivi du délai (30 jours)", "My requests & 30-day deadline tracker")}
          </h2>
          <Link
            href={directReportHref}
            className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0f766e] hover:underline"
          >
            <FolderLock className="w-3.5 h-3.5" />
            {tr("Accéder directement aux signalements (organismes)", "Go straight to official Reports")}
          </Link>
        </div>

        {letters.length === 0 ? (
          <Card className="p-6 text-sm text-slate-600">
            {tr(
              "Aucune lettre enregistrée pour le moment. Préparez votre première demande ci-dessus pour l'envoyer par email (ou copier dans un portail officiel) et lancer le compteur de 30 jours.",
              "No letters yet. Prepare your first request above to email it (or paste into an official portal) and start the 30-day countdown."
            )}
          </Card>
        ) : (
          letters.map((l) => {
            const isEditable = l.status === "draft" || l.status === "ready";
            const isEditingThis = editingId === l.id;
            return (
              <Card key={l.id} className="p-5 sm:p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-bold text-base text-slate-900 m-0">{l.subject}</h3>
                      <Badge variant={l.status === "sent" ? "indigo" : l.status === "resolved" ? "emerald" : l.status === "escalated" ? "rose" : "slate"}>
                        {formatLetterStatus(l.status)}
                      </Badge>
                      {l.recheck_status && l.recheck_status !== "pending" && (
                        <Badge variant={l.recheck_status === "removed_verified" ? "emerald" : "amber"}>
                          {formatRecheckStatus(l.recheck_status)}
                        </Badge>
                      )}
                      {l.overdue && (
                        <Badge variant="rose">
                          {tr("Délai 30j expiré — Escalade aux organismes disponible", "30d expired — Authority escalation ready")}
                        </Badge>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-1 mb-0">
                      {tr("Destinataire", "Recipient")} : {l.controller_name} ({l.controller_email || tr("portail officiel / non saisi", "official portal / no email")}) • {tr("Langue", "Language")} : {l.language.toUpperCase()}
                    </p>
                    {l.source_url && (
                      <p className="text-xs text-slate-500 mt-0.5 mb-0 truncate max-w-2xl">
                        URL : {l.source_url}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {l.deadline_at && (
                      <div className="text-xs font-semibold inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 text-slate-800">
                        <Clock className="w-3.5 h-3.5 text-[#0f766e]" />
                        {tr("Échéance", "Deadline")}: {l.deadline_at.slice(0, 10)} ({l.days_remaining} {tr("j", "d")})
                      </div>
                    )}
                    {isEditable && !isEditingThis && (
                      <>
                        <button
                          type="button"
                          onClick={() => startEdit(l)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                        >
                          <Pencil className="w-3.5 h-3.5" /> {tr("Modifier", "Edit")}
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteDraft(l.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> {tr("Supprimer", "Delete")}
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {isEditingThis ? (
                  <div className="space-y-3 p-4 rounded-xl border border-teal-200 bg-teal-50/40">
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Objet", "Subject")}</label>
                        <input
                          type="text"
                          value={editSubject}
                          onChange={(e) => setEditSubject(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("URL concernée", "Target URL")}</label>
                        <input
                          type="text"
                          value={editSourceUrl}
                          onChange={(e) => setEditSourceUrl(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Destinataire", "Recipient")}</label>
                        <input
                          type="text"
                          value={editControllerName}
                          onChange={(e) => setEditControllerName(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Email du responsable", "Recipient email")}</label>
                        <input
                          type="email"
                          value={editControllerEmail}
                          onChange={(e) => setEditControllerEmail(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Contenu de la lettre", "Letter body")}</label>
                      <textarea
                        rows={7}
                        value={editBody}
                        onChange={(e) => setEditBody(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs font-mono"
                      />
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void saveEdit(l.id)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#0f766e] text-white text-xs font-bold cursor-pointer"
                      >
                        <Save className="w-3.5 h-3.5" /> {tr("Enregistrer", "Save changes")}
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" /> {tr("Annuler", "Cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-4 rounded-xl border border-slate-200 font-sans text-slate-800 leading-relaxed m-0">
                    {l.body_text}
                  </pre>
                )}

                {recheckMap[l.id] && (
                  <div className="rounded-xl border border-teal-200 bg-teal-50/70 p-4 space-y-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-slate-900">
                        {tr("Vérification sur le lien source", "Source link verification")} — {formatRecheckStatus(recheckMap[l.id].recheck_status)}
                      </span>
                      {recheckMap[l.id].http_status !== null && (
                        <Badge variant={recheckMap[l.id].http_status === 200 ? "amber" : "emerald"}>
                          HTTP {recheckMap[l.id].http_status}
                        </Badge>
                      )}
                    </div>
                    {recheckMap[l.id].source_url && (
                      <a
                        href={buildTargetFragmentUrl(recheckMap[l.id].source_url, recheckMap[l.id].highlight_terms[0])}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 font-semibold text-[#0f766e] hover:underline break-all"
                      >
                        <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                        {tr("Ouvrir la page source", "Open source URL")}
                      </a>
                    )}
                  </div>
                )}

                <div className="space-y-3 pt-3 border-t border-slate-100">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <label className="flex items-center gap-2 text-xs font-semibold text-slate-800 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(confirmSendMap[l.id])}
                        onChange={(e) => setConfirmSendMap((prev) => ({ ...prev, [l.id]: e.target.checked }))}
                      />
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      {tr("Je confirme l'envoi au destinataire", "I confirm sending to recipient")}
                    </label>

                    {!l.controller_email && (
                      <div className="flex items-center gap-2">
                        <label className="text-[11px] font-semibold text-slate-600">
                          {tr("Email destinataire :", "Recipient email:")}
                        </label>
                        <input
                          type="email"
                          placeholder="dpo@site.com"
                          value={quickEmailMap[l.id] ?? ""}
                          onChange={(e) => setQuickEmailMap((prev) => ({ ...prev, [l.id]: e.target.value }))}
                          className="px-2.5 py-1 rounded-lg border border-slate-300 text-xs w-48 bg-white"
                        />
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-2 justify-end">
                    <button
                      type="button"
                      onClick={() =>
                        sendLetter(
                          l.id,
                          "email",
                          l.body_text,
                          l.subject,
                          quickEmailMap[l.id] ?? l.controller_email,
                          l.controller_email
                        )
                      }
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#0f766e] hover:bg-teal-800 text-white text-xs font-bold cursor-pointer"
                    >
                      <Mail className="w-3.5 h-3.5" /> {tr("Envoyer par email", "Send by email")}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        sendLetter(
                          l.id,
                          "gmail",
                          l.body_text,
                          l.subject,
                          quickEmailMap[l.id] ?? l.controller_email,
                          l.controller_email
                        )
                      }
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl border border-teal-300 bg-teal-50 hover:bg-teal-100 text-[#0f766e] text-xs font-bold cursor-pointer"
                    >
                      <ExternalLink className="w-3.5 h-3.5" /> {tr("Ouvrir dans Gmail", "Open in Gmail")}
                    </button>
                    <button
                      type="button"
                      onClick={() => sendLetter(l.id, "copy", l.body_text, l.subject)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Copy className="w-3.5 h-3.5" /> {tr("Copier", "Copy")}
                    </button>
                    <button
                      type="button"
                      onClick={() => sendLetter(l.id, "download", l.body_text, l.subject)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> {tr("Télécharger .txt", "Download .txt")}
                    </button>
                    <button
                      type="button"
                      onClick={() => triggerRecheck(l)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold cursor-pointer"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> {tr("Revérifier le site", "Recheck site")}
                    </button>
                    {!l.overdue && l.status !== "escalated" && (
                      <button
                        type="button"
                        onClick={() => simulateOverdue(l.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-semibold cursor-pointer"
                      >
                        {tr("Simuler +31j sans réponse", "Simulate 31d no-reply")}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={!l.overdue && l.status !== "escalated"}
                      onClick={() => escalateToReport(l)}
                      title={
                        !l.overdue && l.status !== "escalated"
                          ? tr("Disponible après expiration du délai de 30 jours sans réponse", "Enabled after 30 days without reply")
                          : tr("Saisir un organisme officiel dans Signalements", "Escalate to official authority in Reports")
                      }
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
                        l.overdue || l.status === "escalated"
                          ? "bg-rose-600 hover:bg-rose-700 text-white shadow-sm cursor-pointer"
                          : "bg-slate-200 text-slate-400 cursor-not-allowed"
                      }`}
                    >
                      <AlertTriangle className="w-3.5 h-3.5" />
                      {tr("Saisir un organisme (Signalement)", "Escalate to authority")}
                    </button>
                  </div>
                </div>
              </Card>
            );
          })
        )}
      </div>
    </div>
  );
}

export default function WrappedLettersPage() {
  return (
    <CWorkspaceShell>
      <LettersPage />
    </CWorkspaceShell>
  );
}
