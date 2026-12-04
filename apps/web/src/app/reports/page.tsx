"use client";

import React, { useEffect, useState } from "react";
import { FolderLock, ShieldCheck, ArrowUpRight, Download, CheckCircle2 } from "lucide-react";
import { apiFetch, IncidentReport, VerifiedRecipient } from "@/lib/api-client";
import { Badge, Card, EvidencePanel, useToast } from "@/components/ui";

export default function ReportsPage() {
  const { pushToast } = useToast();
  const [recipients, setRecipients] = useState<VerifiedRecipient[]>([]);
  const [reports, setReports] = useState<IncidentReport[]>([]);
  const [tab, setTab] = useState<"create" | "directory">("create");

  const [category, setCategory] = useState("impersonation");
  const [recipientId, setRecipientId] = useState("rec-meta");
  const [title, setTitle] = useState("Signalement faux profil usurpant mon identité");
  const [summary, setSummary] = useState("Un compte public utilise mon nom et ma photo de profil sans autorisation.");
  const [evidenceUrl, setEvidenceUrl] = useState("https://social.example.invalid/fake-profile-42");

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
        }),
      });
      pushToast("Brouillon et dossier de preuves SHA-256 créés (validation humaine requise)", "success");
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Erreur création dossier", "error");
    }
  };

  const validateReport = async (id: string) => {
    await apiFetch(`/api/v1/reports/${id}/validate`, {
      method: "POST",
      body: JSON.stringify({ human_validated: true }),
    });
    pushToast("Signalement validé humainement et soumis (FR-S103)", "success");
    await loadAll();
  };

  const escalateReport = async (id: string) => {
    await apiFetch(`/api/v1/reports/${id}/escalate`, {
      method: "POST",
      body: JSON.stringify({
        authority_recipient_id: "rec-inpdp",
        escalation_note: "Absence de retrait après signalement plateforme — escalade INPDP",
      }),
    });
    pushToast("Dossier d'escalade INPDP généré avec chronologie (FR-S86)", "info");
    await loadAll();
  };

  const exportDossier = (r: IncidentReport) => {
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `dossier-preuves-${r.id.slice(0, 8)}.json`;
    a.click();
    pushToast("Dossier de preuves reproductible exporté (JSON)", "success");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <FolderLock className="w-6 h-6 text-indigo-600" />
            C2 — Signalements, Escalade & Dossier de Preuves
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            Usurpation, contenu intime, harcèlement, fuite ou fraude • Validation humaine obligatoire (FR-S103).
          </p>
        </div>

        <div className="flex gap-2 bg-slate-200/70 p-1 rounded-xl">
          <button
            onClick={() => setTab("create")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "create" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"}`}
          >
            Mes signalements ({reports.length})
          </button>
          <button
            onClick={() => setTab("directory")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "directory" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"}`}
          >
            Annuaire vérifié ({recipients.length})
          </button>
        </div>
      </div>

      {tab === "directory" ? (
        <div className="grid md:grid-cols-2 gap-4">
          {recipients.map((rec) => (
            <Card key={rec.id} className="p-5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-bold text-sm text-slate-900">{rec.name}</h3>
                <Badge variant="emerald">Vérifié le {rec.verified_on}</Badge>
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
                Portail officiel <ArrowUpRight className="w-3.5 h-3.5" />
              </a>
            </Card>
          ))}
        </div>
      ) : (
        <>
          <Card className="p-6 space-y-4">
            <h3 className="font-bold text-lg text-slate-900">Nouveau signalement assisté</h3>
            <form onSubmit={createDraft} className="space-y-3">
              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Catégorie (FR-S100)</label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                  >
                    <option value="impersonation">Usurpation d&apos;identité</option>
                    <option value="intimate_content">Contenu intime non consenti</option>
                    <option value="harassment">Cyberharcèlement</option>
                    <option value="breach">Fuite / compromission de données</option>
                    <option value="fraud">Fraude / hameçonnage</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Destinataire vérifié (FR-S101)</label>
                  <select
                    value={recipientId}
                    onChange={(e) => setRecipientId(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                  >
                    {recipients.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} (vérifié {r.verified_on})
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
                  placeholder="Titre du dossier"
                  className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
                />
                <input
                  type="text"
                  value={evidenceUrl}
                  onChange={(e) => setEvidenceUrl(e.target.value)}
                  placeholder="URL de la preuve"
                  className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
                />
              </div>
              <textarea
                rows={3}
                required
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                placeholder="Résumé factuel de l'incident..."
              />
              <button
                type="submit"
                className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
              >
                Générer le brouillon & dossier de preuves
              </button>
            </form>
          </Card>

          <div className="space-y-4">
            {reports.map((r) => (
              <Card key={r.id} className="p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h4 className="font-bold text-slate-900">{r.title}</h4>
                      <Badge variant={r.human_validated ? "emerald" : "amber"}>
                        {r.human_validated ? "Validé par l'utilisateur" : "Validation humaine requise"}
                      </Badge>
                      <Badge variant="indigo">{r.status}</Badge>
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      Destinataire : {r.recipient_name} (vérifié le {r.recipient_verified_on})
                    </p>
                  </div>
                  <button
                    onClick={() => exportDossier(r)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-semibold hover:bg-slate-50"
                  >
                    <Download className="w-3.5 h-3.5" /> Exporter dossier JSON
                  </button>
                </div>

                <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-3.5 rounded-xl border border-slate-200 font-sans">
                  {r.draft_text}
                </pre>

                <EvidencePanel
                  url={r.evidence_dossier?.source_url}
                  hash={r.evidence_dossier?.capture_sha256}
                  timestamp={r.evidence_dossier?.captured_at}
                />

                {r.escalation_chronology.length > 0 && (
                  <div className="text-xs space-y-1 bg-slate-50 p-3 rounded-xl border border-slate-200">
                    <div className="font-semibold text-slate-700">Chronologie du dossier (FR-S86)</div>
                    {r.escalation_chronology.map((ev, idx) => (
                      <div key={idx} className="text-slate-600">
                        <span className="font-mono">{ev.date.slice(0, 10)}</span> — <strong>{ev.actor}</strong> : {ev.event}
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  {!r.human_validated && (
                    <button
                      onClick={() => validateReport(r.id)}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                    >
                      <CheckCircle2 className="w-4 h-4" /> Valider & Soumettre (FR-S103)
                    </button>
                  )}
                  {r.human_validated && r.status !== "escalated" && (
                    <button
                      onClick={() => escalateReport(r.id)}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                    >
                      <ShieldCheck className="w-4 h-4" /> Escalader à l&apos;INPDP (FR-S86)
                    </button>
                  )}
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
