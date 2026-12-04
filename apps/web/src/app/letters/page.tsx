"use client";

import React, { useEffect, useState } from "react";
import {
  FileText,
  Send,
  Copy,
  Download,
  Clock,
  RefreshCw,
  CheckCircle2,
  Search,
} from "lucide-react";
import { apiFetch, FixtureFinding, LegalLetter } from "@/lib/api-client";
import { Badge, Card, EvidencePanel, Stepper, useToast } from "@/components/ui";

interface ControllerMatch {
  domain: string;
  controller_name: string;
  dpo_email: string;
  whitelisted: boolean;
  verified_on: string;
}

export default function LettersPage() {
  const { pushToast } = useToast();
  const [step, setStep] = useState(0);
  const [findings, setFindings] = useState<FixtureFinding[]>([]);
  const [letters, setLetters] = useState<LegalLetter[]>([]);
  const [controllers, setControllers] = useState<ControllerMatch[]>([]);

  const [selectedFindingId, setSelectedFindingId] = useState("find-001");
  const [reqType, setReqType] = useState("erasure_art17");
  const [lang, setLang] = useState("fr");
  const [controllerName, setControllerName] = useState("Annuaire Public Tunisie");
  const [controllerEmail, setControllerEmail] = useState("dpo@annuaire-public.example.tn");
  const [controllerValidated, setControllerValidated] = useState(true);
  const [sourceUrl, setSourceUrl] = useState("https://annuaire-public.example.tn/profil/amine-ben-ali");
  const [reason, setReason] = useState("Mes coordonnées professionnelles sont publiées sans mon consentement.");
  const [evHash, setEvHash] = useState("");
  const [confirmSendMap, setConfirmSendMap] = useState<Record<string, boolean>>({});

  const loadAll = async () => {
    try {
      const [fRes, lRes, cRes] = await Promise.all([
        apiFetch<{ findings: FixtureFinding[] }>("/api/v1/letters/findings"),
        apiFetch<LegalLetter[]>("/api/v1/letters"),
        apiFetch<{ matches: ControllerMatch[] }>("/api/v1/letters/controllers"),
      ]);
      setFindings(fRes.findings);
      setLetters(lRes);
      setControllers(cRes.matches);
      if (fRes.findings.length && !evHash) {
        setEvHash(fRes.findings[0].capture_hash);
      }
    } catch {
      // unauthenticated
    }
  };

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pickFinding = (f: FixtureFinding) => {
    setSelectedFindingId(f.id);
    setControllerName(f.controller_hint);
    setControllerEmail(f.controller_email);
    setSourceUrl(f.source_url);
    setEvHash(f.capture_hash);
    setStep(1);
  };

  const generateLetter = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/v1/letters/generate", {
        method: "POST",
        body: JSON.stringify({
          finding_id: selectedFindingId,
          request_type: reqType,
          language: lang,
          controller_name: controllerName,
          controller_email: controllerEmail,
          controller_validated: controllerValidated,
          source_url: sourceUrl,
          bounded_reason: reason,
          evidence_hash: evHash,
        }),
      });
      pushToast("Lettre assemblée localement avec succès (Jinja2)", "success");
      setStep(2);
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Erreur de génération", "error");
    }
  };

  const sendLetter = async (id: string, channel: "copy" | "download" | "smtp", bodyText: string, subject: string) => {
    const confirmed = Boolean(confirmSendMap[id]);
    if (!confirmed) {
      pushToast("Cochez la confirmation humaine explicite avant l'envoi (FR-S84)", "error");
      return;
    }
    try {
      await apiFetch(`/api/v1/letters/${id}/send`, {
        method: "POST",
        body: JSON.stringify({ channel, confirm_send: true }),
      });
      if (channel === "copy") {
        navigator.clipboard.writeText(bodyText);
        pushToast("Copié dans le presse-papiers et journalisé (échéance 30 jours activée)", "success");
      } else if (channel === "download") {
        const blob = new Blob([`${subject}\n\n${bodyText}`], { type: "text/plain;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `demande-rgpd-${id.slice(0, 8)}.txt`;
        a.click();
        pushToast("Lettre téléchargée et échéance 30 jours démarrée", "success");
      } else {
        pushToast("Envoyé par SMTP (adresse whitelistée) et journalisé", "success");
      }
      await loadAll();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Erreur lors de l'envoi", "error");
    }
  };

  const simulateOverdue = async (id: string) => {
    await apiFetch(`/api/v1/letters/${id}/simulate-clock`, {
      method: "POST",
      body: JSON.stringify({ days_elapsed: 31 }),
    });
    pushToast("Horloge simulée (+31 jours) : alerte d'échéance dépassée", "info");
    await loadAll();
  };

  const triggerRecheck = async (id: string) => {
    const res = await apiFetch<{ recheck_status: string }>(`/api/v1/letters/${id}/recheck`, { method: "POST" });
    pushToast(`Re-vérification effectuée : ${res.recheck_status}`, "info");
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <FileText className="w-6 h-6 text-indigo-600" />
            C1 — Lettres RGPD / Loi 2004-63 & Suivi des Délais
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            De l&apos;exposition confirmée (I-16) à la demande légale prête à envoyer, tracée sur 30 jours.
          </p>
        </div>
        <Stepper steps={["1. Source", "2. Modèle & DPO", "3. Envoi & Suivi"]} current={step} />
      </div>

      {/* Step 1: Select Finding Fixture */}
      <Card className="p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-sm text-slate-900">
            Expositions confirmées disponibles (Contrat I-16)
          </h3>
          <Badge variant="indigo">Preuves SHA-256 liées</Badge>
        </div>
        <div className="grid md:grid-cols-3 gap-3">
          {findings.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => pickFinding(f)}
              className={`text-start p-3.5 rounded-xl border transition-all ${
                selectedFindingId === f.id
                  ? "border-indigo-500 bg-indigo-50/70 ring-2 ring-indigo-100"
                  : "border-slate-200 hover:border-slate-300 bg-white"
              }`}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="font-semibold text-xs text-slate-900">{f.domain}</span>
                <Badge variant={f.severity === "critical" ? "rose" : "amber"}>{f.category}</Badge>
              </div>
              <p className="text-xs text-slate-600 line-clamp-2">{f.masked_excerpt}</p>
            </button>
          ))}
        </div>
      </Card>

      {/* Step 2: Legal Template + DPO Identification Assistant */}
      <Card className="p-6 space-y-5">
        <h3 className="font-bold text-lg text-slate-900">Configurer la demande légale</h3>
        <form onSubmit={generateLetter} className="space-y-4">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Fondement / Type (FR-S80)</label>
              <select
                value={reqType}
                onChange={(e) => setReqType(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              >
                <option value="erasure_art17">Effacement (RGPD Art. 17)</option>
                <option value="access_art15">Droit d&apos;accès (Art. 15)</option>
                <option value="rectification_art16">Rectification (Art. 16)</option>
                <option value="objection_art21">Opposition (Art. 21)</option>
                <option value="delisting">Déréférencement moteur</option>
                <option value="inpdp_2004_63">Loi tunisienne 2004-63 / INPDP</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Langue (FR/EN/AR)</label>
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              >
                <option value="fr">Français (obligatoire)</option>
                <option value="en">English</option>
                <option value="ar">العربية</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Responsable / DPO (FR-S83)</label>
              <input
                type="text"
                required
                value={controllerName}
                onChange={(e) => setControllerName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Email DPO (liste blanche)</label>
              <input
                type="email"
                value={controllerEmail}
                onChange={(e) => setControllerEmail(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
          </div>

          {/* DPO Quick Pick Assistant */}
          <div className="flex flex-wrap items-center gap-2 text-xs bg-slate-50 p-3 rounded-xl border border-slate-200">
            <span className="font-semibold text-slate-700 inline-flex items-center gap-1">
              <Search className="w-3.5 h-3.5" /> Assistant DPO vérifiés :
            </span>
            {controllers.map((c) => (
              <button
                key={c.dpo_email}
                type="button"
                onClick={() => {
                  setControllerName(c.controller_name);
                  setControllerEmail(c.dpo_email);
                  setControllerValidated(true);
                }}
                className="px-2.5 py-1 rounded-lg bg-white border border-slate-300 hover:border-indigo-400 text-slate-700"
              >
                {c.controller_name}
              </button>
            ))}
          </div>

          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">URL concernée</label>
              <input
                type="text"
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Motif court borné (FR-S82, masqué automatiquement)</label>
              <input
                type="text"
                maxLength={280}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={controllerValidated}
                onChange={(e) => setControllerValidated(e.target.checked)}
              />
              Je valide l&apos;identité du responsable de traitement / DPO identifié (FR-S83)
            </label>
            <button
              type="submit"
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm"
            >
              Assembler la lettre localement
            </button>
          </div>
        </form>
      </Card>

      {/* Step 3: Tracked Letters & Deadlines */}
      <div className="space-y-4">
        <h3 className="font-bold text-lg text-slate-900">Suivi des demandes & Échéances légales (1 mois)</h3>
        {letters.map((l) => (
          <Card key={l.id} className="p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h4 className="font-bold text-slate-900">{l.subject}</h4>
                  <Badge variant={l.status === "sent" ? "indigo" : l.status === "resolved" ? "emerald" : "slate"}>
                    {l.status}
                  </Badge>
                  {l.whitelisted_recipient && <Badge variant="emerald">Destinataire liste blanche</Badge>}
                  {l.overdue && <Badge variant="rose">Échéance dépassée — Escalade C2 recommandée</Badge>}
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  DPO : {l.controller_name} ({l.controller_email || "aucun email"}) • Langue : {l.language.toUpperCase()}
                </p>
              </div>
              {l.deadline_at && (
                <div className="text-xs font-semibold inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 text-slate-800">
                  <Clock className="w-3.5 h-3.5 text-indigo-600" />
                  Échéance : {l.deadline_at.slice(0, 10)} ({l.days_remaining} j)
                </div>
              )}
            </div>

            <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-4 rounded-xl border border-slate-200 font-sans text-slate-800 leading-relaxed">
              {l.body_text}
            </pre>

            <EvidencePanel hash={l.evidence_hash} title="Empreinte de capture attachée à la demande" />

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(confirmSendMap[l.id])}
                  onChange={(e) => setConfirmSendMap((prev) => ({ ...prev, [l.id]: e.target.checked }))}
                />
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                Confirmation explicite avant action d&apos;envoi (FR-S84)
              </label>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => sendLetter(l.id, "copy", l.body_text, l.subject)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-semibold"
                >
                  <Copy className="w-3.5 h-3.5" /> Copier & Démarrer suivi
                </button>
                <button
                  type="button"
                  onClick={() => sendLetter(l.id, "download", l.body_text, l.subject)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold"
                >
                  <Download className="w-3.5 h-3.5" /> Télécharger .txt
                </button>
                {l.whitelisted_recipient && (
                  <button
                    type="button"
                    onClick={() => sendLetter(l.id, "smtp", l.body_text, l.subject)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-600 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Envoyer SMTP (liste blanche)
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => simulateOverdue(l.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-amber-100 text-amber-900 text-xs font-semibold"
                >
                  Simuler +31j
                </button>
                <button
                  type="button"
                  onClick={() => triggerRecheck(l.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 text-slate-800 text-xs font-semibold"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Re-vérifier ({l.recheck_status})
                </button>
              </div>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
