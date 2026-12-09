"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import { FolderLock, ArrowUpRight, Download, Copy, Mail, ExternalLink } from "lucide-react";
import { apiFetch, IncidentReport, VerifiedRecipient } from "@/lib/api-client";
import { Badge, Card, useToast } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

function ReportsPage() {
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [recipients, setRecipients] = useState<VerifiedRecipient[]>([]);
  const [reports, setReports] = useState<IncidentReport[]>([]);
  const [tab, setTab] = useState<"create" | "directory">("create");

  const [category, setCategory] = useState("impersonation");
  const [recipientId, setRecipientId] = useState("rec-meta");
  const [title, setTitle] = useState("Signalement faux profil usurpant mon identité");
  const [summary, setSummary] = useState("Un compte public utilise mon nom et ma photo de profil sans autorisation.");
  const [evidenceUrl, setEvidenceUrl] = useState("https://social.example.invalid/fake-profile-42");
  const [captureHash, setCaptureHash] = useState("");
  const [fromExpiredLetter, setFromExpiredLetter] = useState(false);

  const loadAll = async () => {
    try {
      const [rec, rep] = await Promise.all([
        apiFetch<VerifiedRecipient[]>("/api/v1/reports/recipients"),
        apiFetch<IncidentReport[]>("/api/v1/reports"),
      ]);
      setRecipients(rec);
      setReports(rep);
    } catch {
      // unauthenticated
    }
  };

  useEffect(() => {
    loadAll();
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const letterId = sp.get("fromLetter");
      if (letterId) {
        const ctrl = sp.get("controller") || "Responsable de traitement";
        const url = sp.get("url") || "";
        const hash = sp.get("hash") || "";
        const sentAt = sp.get("sentAt") || "";
        const deadlineAt = sp.get("deadlineAt") || "";
        setFromExpiredLetter(true);
        setCategory("breach");
        setRecipientId("rec-inpdp");
        setTitle(
          tr(
            `Escalade après délai de 30 jours dépassé — ${ctrl}`,
            `Escalation after 30-day deadline expired — ${ctrl}`
          )
        );
        if (url) setEvidenceUrl(url);
        if (hash) setCaptureHash(hash);
        setSummary(
          tr(
            `Demande RGPD / Loi 2004-63 (réf. ${letterId.slice(0, 8)}) adressée à ${ctrl}${sentAt ? ` le ${sentAt}` : ""}, restée sans traitement après l'échéance légale de 30 jours${deadlineAt ? ` (${deadlineAt})` : ""}. Demande d'intervention auprès de l'autorité.`,
            `GDPR / Law 2004-63 request (ref. ${letterId.slice(0, 8)}) sent to ${ctrl}${sentAt ? ` on ${sentAt}` : ""} remained unresolved past the 30-day statutory deadline${deadlineAt ? ` (${deadlineAt})` : ""}. Escalating to authority.`
          )
        );
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const createDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/v1/reports/draft", {
        method: "POST",
        body: JSON.stringify({
          category,
          recipient_id: recipientId,
          title,
          incident_summary: summary,
          evidence_url: evidenceUrl,
          capture_hash: captureHash,
        }),
      });
      pushToast(tr("Brouillon de signalement créé — prêt à copier, télécharger (.txt) ou envoyer par email", "Report draft created — ready to copy, download (.txt) or email"), "success");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : tr("Erreur création dossier", "Failed to create draft"), "error");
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
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="landing-kicker">{tr("SELF-SEARCH / SIGNALEMENTS & PREUVES", "SELF-SEARCH / REPORTS & EVIDENCE")}</p>
          <h1 className="check-title flex items-center gap-2.5">
            <FolderLock className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
            {tr("Signalements, Escalade & Annuaire Officiel", "Reports, Escalation & Official Directory")}
          </h1>
          <p className="check-intro !mb-0">
            {tr(
              "Usurpation, contenu intime, harcèlement, fuite, fraude ou escalade après 30 jours • Rédigez puis envoyez par email ou portail officiel.",
              "Impersonation, intimate content, harassment, breach, fraud or post-30d escalation • Draft then send via email or official portal."
            )}
          </p>
        </div>

        <div className="flex gap-2 bg-slate-200/70 p-1 rounded-xl">
          <button
            onClick={() => setTab("create")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "create" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"}`}
          >
            {tr("Mes signalements", "My reports")} ({reports.length})
          </button>
          <button
            onClick={() => setTab("directory")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "directory" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"}`}
          >
            {tr("Annuaire vérifié", "Verified directory")} ({recipients.length})
          </button>
        </div>
      </div>

      {tab === "create" && fromExpiredLetter && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50/90 p-4 text-xs text-rose-950 font-medium">
          {tr(
            "Brouillon pré-rempli depuis votre lettre RGPD expirée (délai de 30 jours dépassé). Générez le texte puis copiez-le, téléchargez-le en .txt ou envoyez-le directement par email / portail officiel.",
            "Draft pre-filled from your expired GDPR letter (30-day deadline passed). Generate the text, then copy, download as .txt, or send directly via email / official portal."
          )}
        </div>
      )}

      {tab === "directory" ? (
        <div className="grid md:grid-cols-2 gap-4">
          {recipients.map((rec) => (
            <Card key={rec.id} className="p-5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-bold text-sm text-slate-900">{rec.name}</h3>
                <Badge variant="emerald">{tr("Vérifié le", "Verified on")} {rec.verified_on}</Badge>
              </div>
              <div className="text-xs text-slate-600">
                Type : <strong>{rec.kind}</strong> • Email : <code className="bg-slate-100 px-1.5 py-0.5 rounded">{rec.email}</code>
              </div>
              <a
                href={rec.portal_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline"
              >
                {tr("Portail officiel", "Official portal")} <ArrowUpRight className="w-3.5 h-3.5" />
              </a>
            </Card>
          ))}
        </div>
      ) : (
        <>
          <Card className="p-6 space-y-4">
            <h3 className="font-bold text-lg text-slate-900">{tr("Nouveau signalement assisté", "New assisted incident report")}</h3>
            <form onSubmit={createDraft} className="space-y-3">
              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Catégorie (FR-S100)", "Category (FR-S100)")}</label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                  >
                    <option value="impersonation">{tr("Usurpation d'identité", "Impersonation")}</option>
                    <option value="intimate_content">{tr("Contenu intime non consenti", "Non-consensual intimate content")}</option>
                    <option value="harassment">{tr("Cyberharcèlement", "Harassment")}</option>
                    <option value="breach">{tr("Fuite / compromission de données", "Data breach")}</option>
                    <option value="fraud">{tr("Fraude / hameçonnage", "Fraud / Phishing")}</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Destinataire vérifié (FR-S101)", "Verified recipient (FR-S101)")}</label>
                  <select
                    value={recipientId}
                    onChange={(e) => setRecipientId(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                  >
                    {recipients.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} ({tr("vérifié", "verified")} {r.verified_on})
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid sm:grid-cols-2 gap-3">
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder={tr("Titre du dossier", "Report title")}
                  className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
                />
                <input
                  type="text"
                  value={evidenceUrl}
                  onChange={(e) => setEvidenceUrl(e.target.value)}
                  placeholder={tr("URL de la preuve", "Evidence URL")}
                  className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
                />
              </div>
              <textarea
                rows={3}
                required
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                placeholder={tr("Résumé factuel de l'incident...", "Factual incident summary...")}
              />
              <button
                type="submit"
                className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
              >
                {tr("Générer le brouillon de signalement", "Generate report draft")}
              </button>
            </form>
          </Card>

          <div className="space-y-4">
            {reports.map((r) => {
              const matchedRec = recipients.find(
                (rec) => rec.email === r.recipient_email || rec.name === r.recipient_name
              );
              const mailtoHref = `mailto:${encodeURIComponent(r.recipient_email)}?subject=${encodeURIComponent(r.title)}&body=${encodeURIComponent(r.draft_text)}`;
              return (
                <Card key={r.id} className="p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <h4 className="font-bold text-slate-900">{r.title}</h4>
                        <Badge variant="indigo">{r.category}</Badge>
                      </div>
                      <p className="text-xs text-slate-500 mt-1">
                        {tr("Destinataire", "Recipient")}: {r.recipient_name} ({r.recipient_email} • {tr("vérifié le", "verified on")} {r.recipient_verified_on})
                      </p>
                      {r.evidence_dossier?.source_url && (
                        <p className="text-xs text-slate-500 mt-0.5 truncate max-w-2xl">
                          {tr("Lien concerné", "Concerned URL")}: {r.evidence_dossier.source_url}
                        </p>
                      )}
                    </div>
                  </div>

                  <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-3.5 rounded-xl border border-slate-200 font-sans">
                    {r.draft_text}
                  </pre>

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
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                    >
                      <Mail className="w-3.5 h-3.5" /> {tr("Envoyer par Email", "Send via Email")}
                    </a>
                    {matchedRec?.portal_url && (
                      <a
                        href={matchedRec.portal_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-800 text-xs font-semibold"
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
