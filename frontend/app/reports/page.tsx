"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  FolderLock,
  ArrowUpRight,
  Download,
  Copy,
  Mail,
  ExternalLink,
  FileText,
  ArrowRight,
  Pencil,
  Trash2,
  Save,
  X,
} from "lucide-react";
import { apiFetch, IncidentReport, LegalLetter, VerifiedRecipient } from "@/lib/api-client";
import { Badge, Card, useConfirm, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

function ReportsPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const confirm = useConfirm();
  const [recipients, setRecipients] = useState<VerifiedRecipient[]>([]);
  const [reports, setReports] = useState<IncidentReport[]>([]);
  const [letters, setLetters] = useState<LegalLetter[]>([]);
  const [tab, setTab] = useState<"create" | "directory">("create");

  const [category, setCategory] = useState("breach");
  const [customCategory, setCustomCategory] = useState("");
  const [recipientId, setRecipientId] = useState("rec-inpdp");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [evidenceUrl, setEvidenceUrl] = useState("");
  const [captureHash, setCaptureHash] = useState("");
  const [linkedLetterId, setLinkedLetterId] = useState<string>("");
  const [fromRgpdContext, setFromRgpdContext] = useState<"expired" | "direct" | null>(null);

  // Inline edit state for report drafts (status === "draft")
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editCategory, setEditCategory] = useState("");
  const [editUrl, setEditUrl] = useState("");
  const [editDraftText, setEditDraftText] = useState("");

  const formatCategory = (cat: string) => {
    switch (cat) {
      case "breach":
        return tr("Non-respect RGPD / Fuite de données", "GDPR non-compliance / Data breach");
      case "impersonation":
        return tr("Usurpation d'identité", "Impersonation");
      case "intimate_content":
        return tr("Contenu intime non consenti", "Non-consensual intimate content");
      case "harassment":
        return tr("Cyberharcèlement", "Harassment");
      case "fraud":
        return tr("Fraude / Hameçonnage", "Fraud / Phishing");
      default:
        return cat;
    }
  };

  const loadAll = async () => {
    try {
      const [rec, rep, letList] = await Promise.all([
        apiFetch<VerifiedRecipient[]>("/api/v1/reports/recipients"),
        apiFetch<IncidentReport[]>("/api/v1/reports"),
        apiFetch<LegalLetter[]>("/api/v1/letters").catch(() => [] as LegalLetter[]),
      ]);
      setRecipients(rec);
      setReports(rep);
      setLetters(letList);
    } catch {
      // unauthenticated
    }
  };

  const applyLetterToReport = (l: LegalLetter) => {
    const ctrl = l.controller_name || tr("Responsable du site", "Website controller");
    const sentAt = l.sent_at ? l.sent_at.slice(0, 10) : "";
    const deadlineAt = l.deadline_at ? l.deadline_at.slice(0, 10) : "";
    setLinkedLetterId(l.id);
    setFromRgpdContext(l.overdue ? "expired" : "direct");
    setCategory("breach");
    setCustomCategory("");
    setRecipientId("rec-inpdp");
    setEvidenceUrl(l.source_url || "");
    setCaptureHash(l.evidence_hash || "");
    setTitle(
      l.overdue
        ? tr(
          `Saisine RGPD après délai de 30 jours dépassé — ${ctrl}`,
          `GDPR escalation after 30-day deadline expired — ${ctrl}`
        )
        : tr(
          `Signalement lié à la démarche RGPD — ${ctrl}`,
          `Report linked to GDPR request — ${ctrl}`
        )
    );
    setSummary(
      l.overdue
        ? tr(
          `Demande RGPD / Loi 2004-63 (réf. ${l.id.slice(0, 8)}) adressée à ${ctrl}${sentAt ? ` le ${sentAt}` : ""}, restée sans traitement après l'échéance légale de 30 jours${deadlineAt ? ` (${deadlineAt})` : ""}. Demande d'intervention auprès de l'autorité compétente.`,
          `GDPR / Law 2004-63 request (ref. ${l.id.slice(0, 8)}) sent to ${ctrl}${sentAt ? ` on ${sentAt}` : ""} remained unresolved past the 30-day statutory deadline${deadlineAt ? ` (${deadlineAt})` : ""}. Escalating to the competent authority.`
        )
        : tr(
          `Signalement lié à ma demande RGPD (réf. ${l.id.slice(0, 8)} : ${l.subject}) concernant mes données publiées sur ${l.source_url || ctrl}. Sollicite l'appui de l'organisme officiel.`,
          `Report linked to my GDPR request (ref. ${l.id.slice(0, 8)}: ${l.subject}) regarding personal data exposed on ${l.source_url || ctrl}. Requesting official authority review.`
        )
    );
  };

  useEffect(() => {
    void loadAll();
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const letterId = sp.get("fromLetter") || "";
      const ctrl = sp.get("controller") || "";
      const url = sp.get("url") || "";
      const reason = sp.get("reason") || "";
      const hash = sp.get("hash") || "";
      const sentAt = sp.get("sentAt") || "";
      const deadlineAt = sp.get("deadlineAt") || "";

      if (letterId || url || ctrl) {
        if (letterId) setLinkedLetterId(letterId);
        const targetLabel = ctrl || url || tr("le site concerné", "the target website");
        const isExpiredContext = Boolean(letterId && deadlineAt);
        setFromRgpdContext(isExpiredContext ? "expired" : "direct");
        setCategory("breach");
        setRecipientId("rec-inpdp");
        if (url) setEvidenceUrl(url);
        if (hash) setCaptureHash(hash);

        setTitle(
          letterId
            ? tr(
              `Saisine RGPD / Organisme — ${targetLabel}`,
              `GDPR Authority Escalation — ${targetLabel}`
            )
            : tr(
              `Signalement RGPD — Données personnelles publiées sur ${targetLabel}`,
              `GDPR Report — Personal data exposed on ${targetLabel}`
            )
        );
        setSummary(
          letterId
            ? tr(
              `Demande RGPD / Loi 2004-63 (réf. ${letterId.slice(0, 8)}) adressée à ${targetLabel}${sentAt ? ` le ${sentAt}` : ""}${deadlineAt ? ` (échéance 30j : ${deadlineAt})` : ""}.${reason ? ` Motif : ${reason}` : ""} Demande d'intervention auprès de l'autorité compétente.`,
              `GDPR / Law 2004-63 request (ref. ${letterId.slice(0, 8)}) sent to ${targetLabel}${sentAt ? ` on ${sentAt}` : ""}${deadlineAt ? ` (30d deadline: ${deadlineAt})` : ""}.${reason ? ` Reason: ${reason}` : ""} Requesting authority intervention.`
            )
            : tr(
              `Signalement relatif au maintien ou à la publication non autorisée de mes données personnelles sur ${url || targetLabel}.${reason ? ` Détails : ${reason}` : ""}`,
              `Report concerning unauthorized exposure or retention of my personal data on ${url || targetLabel}.${reason ? ` Details: ${reason}` : ""}`
            )
        );
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const createDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    const resolvedCategory = category === "other" ? customCategory.trim() : category;
    if (!resolvedCategory) {
      pushToast(tr("Saisissez votre catégorie personnalisée.", "Please enter a custom category."), "error");
      return;
    }
    try {
      await apiFetch("/api/v1/reports/draft", {
        method: "POST",
        body: JSON.stringify({
          category: resolvedCategory,
          recipient_id: recipientId,
          title,
          incident_summary: summary,
          evidence_url: evidenceUrl,
          capture_hash: captureHash,
        }),
      });
      pushToast(
        tr("Brouillon généré — vous pouvez le modifier ou le supprimer avant envoi.", "Draft generated — you can edit or delete it before sending."),
        "success"
      );
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur création dossier", "Failed to create draft"), "error");
    }
  };

  const startEdit = (r: IncidentReport) => {
    setEditingId(r.id);
    setEditTitle(r.title);
    setEditCategory(r.category);
    setEditUrl(r.evidence_dossier?.source_url || "");
    setEditDraftText(r.draft_text);
  };

  const saveEdit = async (id: string) => {
    try {
      await apiFetch(`/api/v1/reports/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: editTitle,
          category: editCategory,
          evidence_url: editUrl,
          draft_text: editDraftText,
        }),
      });
      setEditingId(null);
      pushToast(tr("Signalement modifié", "Report updated"), "success");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Modification impossible", "Update failed"), "error");
    }
  };

  const deleteDraft = async (id: string) => {
    const ok = await confirm({
      title: tr("Supprimer le brouillon", "Delete Draft"),
      message: tr("Supprimer ce brouillon de signalement ?", "Delete this report draft?"),
      confirmLabel: tr("Supprimer", "Delete"),
      tone: "danger",
    });
    if (!ok) return;
    try {
      await apiFetch(`/api/v1/reports/${id}`, { method: "DELETE" });
      if (editingId === id) setEditingId(null);
      pushToast(tr("Signalement supprimé", "Report deleted"), "info");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Suppression impossible", "Deletion failed"), "error");
    }
  };

  const copyReport = (r: IncidentReport) => {
    navigator.clipboard.writeText(`${r.title}\n\n${r.draft_text}`);
    pushToast(tr("Texte du signalement copié dans le presse-papiers", "Report text copied to clipboard"), "success");
  };

  const downloadReportTxt = (r: IncidentReport) => {
    const blob = new Blob([`${r.title}\n\n${r.draft_text}`], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `signalement-${r.id.slice(0, 8)}.txt`;
    a.click();
    pushToast(tr("Signalement téléchargé en .txt", "Report downloaded as .txt"), "success");
  };

  return (
    <div className="space-y-8 pb-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-2">
          <h1 className="check-title flex items-center gap-2.5">
            <FolderLock className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
            {tr("Signalements & Annuaire Officiel", "Reports & Official Directory")}
          </h1>
          <p className="check-intro !mb-0 max-w-2xl">
            {tr(
              "Escalade RGPD : Saisissez les organismes officiels (INPDP, CNIL, plateformes, TunCERT) après un délai de 30 jours resté sans réponse à votre lettre RGPD, ou immédiatement en cas d'atteinte grave.",
              "GDPR Escalation: Contact official authorities (INPDP, CNIL, platforms, TunCERT) after an unanswered 30-day GDPR letter, or immediately for severe violations."
            )}
          </p>
        </div>

        <div className="flex gap-2 bg-slate-200/70 p-1 rounded-xl">
          <button
            onClick={() => setTab("create")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${tab === "create" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"}`}
          >
            {tr("Mes signalements", "My reports")} ({reports.length})
          </button>
          <button
            onClick={() => setTab("directory")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${tab === "directory" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"}`}
          >
            {tr("Annuaire vérifié", "Verified directory")} ({recipients.length})
          </button>
        </div>
      </div>

      {tab === "create" && fromRgpdContext && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50/80 p-4 text-xs text-slate-800 font-medium flex flex-wrap items-center justify-between gap-3">
          <span>
            {fromRgpdContext === "expired"
              ? tr(
                "Dossier pré-rempli depuis votre lettre RGPD dont le délai légal de 30 jours est expiré.",
                "Report pre-filled from your expired 30-day GDPR letter."
              )
              : tr(
                "Dossier relié directement à votre démarche RGPD en cours.",
                "Report directly linked to your active GDPR request."
              )}
          </span>
          <Link href="/letters" className="text-[#0f766e] font-bold hover:underline inline-flex items-center gap-1">
            {tr("Revenir aux Lettres RGPD", "Back to GDPR Letters")} <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      {tab === "directory" ? (
        <div className="grid md:grid-cols-2 gap-4">
          {recipients.map((rec) => (
            <Card key={rec.id} className="p-5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-bold text-sm text-slate-900 m-0">{rec.name}</h3>
                <Badge variant="emerald">{tr("Vérifié le", "Verified on")} {rec.verified_on}</Badge>
              </div>
              <div className="text-xs text-slate-600">
                Type : <strong>{rec.kind}</strong> • Email : <code className="bg-slate-100 px-1.5 py-0.5 rounded">{rec.email}</code>
              </div>
              <a
                href={rec.portal_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#0f766e] hover:underline"
              >
                {tr("Portail officiel", "Official portal")} <ArrowUpRight className="w-3.5 h-3.5" />
              </a>
            </Card>
          ))}
        </div>
      ) : (
        <>
          {letters.length > 0 && (
            <Card className="p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-bold text-sm text-slate-900 m-0 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-[#0f766e]" />
                  {tr("Rattacher ce signalement à une lettre RGPD existante", "Link this report to an existing GDPR letter")}
                </h2>
                <Link href="/letters" className="text-xs font-semibold text-[#0f766e] hover:underline">
                  {tr("Voir toutes mes lettres", "View all letters")}
                </Link>
              </div>
              <div className="grid md:grid-cols-3 gap-3">
                {letters.slice(0, 3).map((l) => (
                  <button
                    key={l.id}
                    type="button"
                    onClick={() => applyLetterToReport(l)}
                    className={`text-start p-3.5 rounded-xl border transition-all cursor-pointer ${linkedLetterId === l.id
                        ? "border-[#0f766e] bg-teal-50/70 ring-2 ring-teal-500/20"
                        : "border-slate-200 hover:border-[#0f766e] bg-white"
                      }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-semibold text-xs text-slate-900 truncate">{l.controller_name}</span>
                      <Badge variant={l.overdue ? "rose" : "indigo"}>
                        {l.overdue ? tr("30j expirés", "30d expired") : l.status}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-600 line-clamp-2 m-0">{l.source_url || l.subject}</p>
                  </button>
                ))}
              </div>
            </Card>
          )}

          <Card className="p-6 sm:p-7 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-bold text-lg text-slate-900 m-0">
                {tr("Préparer un signalement auprès d'un organisme", "Prepare an official authority report")}
              </h2>
              <Link href="/letters" className="text-xs font-semibold text-[#0f766e] hover:underline inline-flex items-center gap-1">
                <FileText className="w-3.5 h-3.5" />
                {tr("Contacter d'abord le site (Lettre RGPD)", "Contact website first (GDPR Letter)")}
              </Link>
            </div>

            <form onSubmit={createDraft} className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <label className="block text-xs font-semibold text-slate-600">{tr("Motif / Catégorie", "Reason / Category")}</label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm bg-white"
                    >
                      <option value="breach">{tr("Non-respect RGPD / Fuite de données", "GDPR non-compliance / Data breach")}</option>
                      <option value="impersonation">{tr("Usurpation d'identité", "Impersonation")}</option>
                      <option value="intimate_content">{tr("Contenu intime non consenti", "Non-consensual intimate content")}</option>
                      <option value="harassment">{tr("Cyberharcèlement", "Harassment")}</option>
                      <option value="fraud">{tr("Fraude / Hameçonnage", "Fraud / Phishing")}</option>
                      <option value="other">{tr("Autre catégorie (saisir librement)", "Other category (specify)")}</option>
                    </select>
                    {category === "other" && (
                      <input
                        type="text"
                        required
                        maxLength={80}
                        value={customCategory}
                        onChange={(e) => setCustomCategory(e.target.value)}
                        placeholder={tr("Précisez votre catégorie (ex: Démarchage abusif)", "Specify category (e.g. Unlawful spam)")}
                        className="w-full px-3 py-2 rounded-xl border border-teal-400 text-sm"
                      />
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-2">{tr("Organisme destinataire vérifié", "Verified official recipient")}</label>
                    <select
                      value={recipientId}
                      onChange={(e) => setRecipientId(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm bg-white"
                    >
                      {recipients.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name} ({tr("vérifié", "verified")} {r.verified_on})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("Objet du signalement", "Report subject")}</label>
                    <input
                      type="text"
                      required
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder={tr("Ex : Refus ou non-réponse RGPD — nomdusite.com", "Ex: Unanswered GDPR request — site.com")}
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("URL concernée (preuve)", "Concerned URL (evidence)")}</label>
                    <input
                      type="text"
                      value={evidenceUrl}
                      onChange={(e) => setEvidenceUrl(e.target.value)}
                      placeholder="https://..."
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1.5">{tr("Résumé factuel des faits & démarches déjà effectuées", "Factual summary & prior steps")}</label>
                  <textarea
                    rows={3}
                    required
                    value={summary}
                    onChange={(e) => setSummary(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
                    placeholder={tr("Décrivez les faits et précisez si une lettre RGPD préalable a été envoyée...", "Describe the facts and mention any prior GDPR request...")}
                  />
                </div>
                <button
                  type="submit"
                  className="px-5 py-2.5 rounded-xl bg-[#0f766e] hover:bg-teal-800 text-white text-sm font-bold border-2 border-slate-900 shadow-[3px_3px_0_#0f1722] cursor-pointer transition-all"
                >
                  {tr("Préparer le dossier de signalement", "Prepare report dossier")}
                </button>
            </form>
          </Card>

          <div className="space-y-4">
            {reports.map((r) => {
              const matchedRec = recipients.find(
                (rec) => rec.email === r.recipient_email || rec.name === r.recipient_name
              );
              const mailtoHref = `mailto:${encodeURIComponent(r.recipient_email)}?subject=${encodeURIComponent(r.title)}&body=${encodeURIComponent(r.draft_text)}`;
              const isEditable = r.status === "draft" && !r.human_validated;
              const isEditingThis = editingId === r.id;

              return (
                <Card key={r.id} className="p-5 sm:p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="font-bold text-base text-slate-900 m-0">{r.title}</h3>
                        <Badge variant="indigo">{formatCategory(r.category)}</Badge>
                      </div>
                      <p className="text-xs text-slate-500 mt-1 mb-0">
                        {tr("Destinataire", "Recipient")}: {r.recipient_name} ({r.recipient_email} • {tr("vérifié le", "verified on")} {r.recipient_verified_on})
                      </p>
                      {r.evidence_dossier?.source_url && (
                        <p className="text-xs text-slate-500 mt-0.5 mb-0 truncate max-w-2xl">
                          {tr("Lien concerné", "Concerned URL")}: {r.evidence_dossier.source_url}
                        </p>
                      )}
                    </div>

                    {isEditable && !isEditingThis && (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => startEdit(r)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                        >
                          <Pencil className="w-3.5 h-3.5" /> {tr("Modifier", "Edit")}
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteDraft(r.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> {tr("Supprimer", "Delete")}
                        </button>
                      </div>
                    )}
                  </div>

                  {isEditingThis ? (
                    <div className="space-y-3 p-4 rounded-xl border border-teal-200 bg-teal-50/40">
                      <div className="grid sm:grid-cols-3 gap-3">
                        <div>
                          <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Objet", "Title")}</label>
                          <input
                            type="text"
                            value={editTitle}
                            onChange={(e) => setEditTitle(e.target.value)}
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Catégorie", "Category")}</label>
                          <input
                            type="text"
                            value={editCategory}
                            onChange={(e) => setEditCategory(e.target.value)}
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("URL concernée", "Target URL")}</label>
                          <input
                            type="text"
                            value={editUrl}
                            onChange={(e) => setEditUrl(e.target.value)}
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                          />
                        </div>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Lettre de signalement", "Report draft text")}</label>
                        <textarea
                          rows={7}
                          value={editDraftText}
                          onChange={(e) => setEditDraftText(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs font-mono"
                        />
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void saveEdit(r.id)}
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
                    <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-4 rounded-xl border border-slate-200 font-sans m-0">
                      {r.draft_text}
                    </pre>
                  )}

                  <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100">
                    <button
                      type="button"
                      onClick={() => copyReport(r)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Copy className="w-3.5 h-3.5" /> {tr("Copier le texte", "Copy text")}
                    </button>
                    <button
                      type="button"
                      onClick={() => downloadReportTxt(r)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> {tr("Télécharger .txt", "Download .txt")}
                    </button>
                    <a
                      href={mailtoHref}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#0f766e] hover:bg-teal-800 text-white text-xs font-semibold"
                    >
                      <Mail className="w-3.5 h-3.5" /> {tr("Envoyer par Email", "Send via Email")}
                    </a>
                    {matchedRec?.portal_url && (
                      <a
                        href={matchedRec.portal_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-teal-200 bg-teal-50 hover:bg-teal-100 text-[#0f766e] text-xs font-semibold"
                      >
                        <ExternalLink className="w-3.5 h-3.5" /> {tr("Ouvrir le portail officiel", "Open official portal")}
                      </a>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

export default function WrappedReportsPage() {
  return (
    <CWorkspaceShell>
      <ReportsPage />
    </CWorkspaceShell>
  );
}
