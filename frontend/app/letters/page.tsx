"use client";

import { CWorkspaceShell } from "@/components/CWorkspaceShell";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  Mail,
  Copy,
  Download,
  Clock,
  RefreshCw,
  CheckCircle2,
  Search,
  ExternalLink,
  AlertTriangle,
} from "lucide-react";
import { apiFetch, FixtureFinding, LegalLetter } from "@/lib/api-client";
import { Badge, Card, Stepper, useToast } from "@/components/ui";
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

function LettersPage() {
  const router = useRouter();
  const { tr } = useI18n();
  const { pushToast } = useToast();
  const [step, setStep] = useState(0);
  const [findings, setFindings] = useState<FixtureFinding[]>([]);
  const [letters, setLetters] = useState<LegalLetter[]>([]);
  const [controllers, setControllers] = useState<ControllerMatch[]>([]);
  const [recheckMap, setRecheckMap] = useState<Record<string, RecheckResult>>({});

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
      pushToast(tr("Lettre assemblée localement avec succès (Jinja2)", "Letter assembled locally (Jinja2)"), "success");
      setStep(2);
      await loadAll();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      if (msg.includes("Missing Bearer token") || msg.includes("Invalid or expired")) {
        pushToast(
          tr(
            "Session démo requise : cliquez sur « Simuler la session (Démo) » en haut de la page ou dans le menu.",
            "Demo session required: click 'Simulate session (Demo)' at the top of the page or in the sidebar."
          ),
          "error"
        );
      } else {
        pushToast(msg || tr("Erreur de génération", "Generation failed"), "error");
      }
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
        return tr("Escaladée en Signalement", "Escalated to Report");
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
    channel: "copy" | "download" | "email",
    bodyText: string,
    subject: string,
    recipientEmail?: string
  ) => {
    const confirmed = Boolean(confirmSendMap[id]);
    if (!confirmed) {
      pushToast(
        tr("Cochez la confirmation d'envoi avant de continuer", "Check send confirmation before continuing"),
        "error"
      );
      return;
    }
    if (channel === "email" && recipientEmail) {
      const mailtoHref = `mailto:${encodeURIComponent(recipientEmail)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(bodyText)}`;
      window.location.href = mailtoHref;
    }
    try {
      await apiFetch(`/api/v1/letters/${id}/send`, {
        method: "POST",
        body: JSON.stringify({ channel, confirm_send: true }),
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
      } else {
        pushToast(tr("Messagerie Courrier ouverte et délai de 30 jours démarré", "Mail app opened and 30-day deadline started"), "success");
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
    pushToast(tr("Test +31 jours appliqué : le délai légal de 30 jours est expiré", "31-day test applied: 30-day deadline expired"), "info");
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

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <p className="landing-kicker">{tr("SELF-SEARCH / ACTIONS LÉGALES RGPD", "SELF-SEARCH / GDPR LEGAL ACTIONS")}</p>
          <h1 className="check-title flex items-center gap-2.5">
            <FileText className="w-7 h-7 text-[#0f766e] dark:text-teal-400 shrink-0" />
            {tr("Lettres RGPD / Loi 2004-63 & Suivi des Délais", "GDPR / Law 2004-63 Letters & Deadline Tracker")}
          </h1>
          <p className="check-intro !mb-0">
            {tr(
              "De l'exposition confirmée à la demande légale prête à envoyer au DPO, avec délai de traitement de 30 jours.",
              "From a confirmed finding to a ready-to-send legal request to the DPO, tracked over a 30-day response deadline."
            )}
          </p>
        </div>
        <Stepper steps={[tr("1. Source", "1. Source"), tr("2. Modèle & DPO", "2. Template & DPO"), tr("3. Envoi & Suivi", "3. Send & Track")]} current={step} />
      </div>

      <Card className="p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-sm text-slate-900">
            {tr("Expositions confirmées disponibles", "Confirmed findings available")}
          </h3>
          <Badge variant="indigo">{tr("Sources vérifiables", "Verifiable sources")}</Badge>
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

      <Card className="p-6 space-y-5">
        <h3 className="font-bold text-lg text-slate-900">{tr("Configurer la demande légale", "Configure legal request")}</h3>
        <form onSubmit={generateLetter} className="space-y-4">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Fondement juridique", "Legal basis")}</label>
              <select
                value={reqType}
                onChange={(e) => setReqType(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              >
                <option value="erasure_art17">{tr("Effacement (RGPD Art. 17)", "Erasure (GDPR Art. 17)")}</option>
                <option value="access_art15">{tr("Droit d'accès (Art. 15)", "Access (Art. 15)")}</option>
                <option value="rectification_art16">{tr("Rectification (Art. 16)", "Rectification (Art. 16)")}</option>
                <option value="objection_art21">{tr("Opposition (Art. 21)", "Objection (Art. 21)")}</option>
                <option value="delisting">{tr("Déréférencement moteur", "Search-engine delisting")}</option>
                <option value="inpdp_2004_63">{tr("Loi tunisienne 2004-63 / INPDP", "Tunisian Law 2004-63 / INPDP")}</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Langue de la lettre", "Letter language")}</label>
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              >
                <option value="fr">Français</option>
                <option value="en">English</option>
                <option value="ar">العربية</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Responsable / DPO", "Controller / DPO")}</label>
              <input
                type="text"
                required
                value={controllerName}
                onChange={(e) => setControllerName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Email du DPO / responsable", "DPO / Controller Email")}</label>
              <input
                type="email"
                value={controllerEmail}
                onChange={(e) => setControllerEmail(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs bg-slate-50 p-3 rounded-xl border border-slate-200">
            <span className="font-semibold text-slate-700 inline-flex items-center gap-1">
              <Search className="w-3.5 h-3.5" /> {tr("Assistant DPO vérifiés :", "Verified DPO directory:")}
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
              <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("URL concernée", "Target URL")}</label>
              <input
                type="text"
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">{tr("Motif de la demande", "Request reason")}</label>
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
              {tr("Je valide l'identité du responsable de traitement / DPO", "I validate the identified Data Controller / DPO")}
            </label>
            <button
              type="submit"
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm"
            >
              {tr("Assembler la lettre localement", "Assemble letter locally")}
            </button>
          </div>
        </form>
      </Card>

      <div className="space-y-4">
        <h3 className="font-bold text-lg text-slate-900">{tr("Suivi des demandes & Échéances légales (1 mois)", "Request tracker & 1-month legal deadlines")}</h3>
        {letters.map((l) => (
          <Card key={l.id} className="p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h4 className="font-bold text-slate-900">{l.subject}</h4>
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
                      {tr("Échéance 30j dépassée — Escalade vers Signalement recommandée", "30-day deadline expired — Escalate to Report")}
                    </Badge>
                  )}
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  DPO : {l.controller_name} ({l.controller_email || tr("aucun email", "no email")}) • {tr("Langue", "Language")} : {l.language.toUpperCase()}
                </p>
                {l.source_url && (
                  <p className="text-xs text-slate-500 mt-0.5 truncate max-w-2xl">
                    {tr("Lien concerné", "Target URL")} : {l.source_url}
                  </p>
                )}
              </div>
              {l.deadline_at && (
                <div className="text-xs font-semibold inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 text-slate-800">
                  <Clock className="w-3.5 h-3.5 text-indigo-600" />
                  {tr("Échéance", "Deadline")}: {l.deadline_at.slice(0, 10)} ({l.days_remaining} {tr("j", "d")})
                </div>
              )}
            </div>

            <pre className="text-xs whitespace-pre-wrap bg-slate-50 p-4 rounded-xl border border-slate-200 font-sans text-slate-800 leading-relaxed">
              {l.body_text}
            </pre>

            {recheckMap[l.id] && (
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-indigo-950">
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
                    className="inline-flex items-center gap-1.5 font-semibold text-indigo-700 hover:underline break-all"
                  >
                    <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                    {tr("Ouvrir la partie ciblée du lien source", "Open targeted section of source URL")}
                  </a>
                )}
                {(recheckMap[l.id].matched_snippet || recheckMap[l.id].concerned_excerpt || l.finding_excerpt) && (
                  <div className="bg-white rounded-lg p-2.5 border border-indigo-100 text-slate-700">
                    <span className="font-semibold text-slate-900">
                      {tr("Extrait où vous êtes concerné : ", "Concerned excerpt: ")}
                    </span>
                    {recheckMap[l.id].matched_snippet || recheckMap[l.id].concerned_excerpt || l.finding_excerpt}
                  </div>
                )}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(confirmSendMap[l.id])}
                  onChange={(e) => setConfirmSendMap((prev) => ({ ...prev, [l.id]: e.target.checked }))}
                />
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                {tr("Je confirme vouloir envoyer cette demande", "I confirm sending this request")}
              </label>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => sendLetter(l.id, "copy", l.body_text, l.subject)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
                >
                  <Copy className="w-3.5 h-3.5" /> {tr("Copier la lettre", "Copy letter")}
                </button>
                <button
                  type="button"
                  onClick={() => sendLetter(l.id, "download", l.body_text, l.subject)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" /> {tr("Télécharger en .txt", "Download .txt")}
                </button>
                {l.controller_email && (
                  <button
                    type="button"
                    onClick={() => sendLetter(l.id, "email", l.body_text, l.subject, l.controller_email)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    <Mail className="w-3.5 h-3.5" /> {tr("Ouvrir dans Courrier", "Send via Mail app")}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => simulateOverdue(l.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-semibold cursor-pointer"
                >
                  {tr("Tester délai expiré (+31j)", "Simulate 31d expiry")}
                </button>
                <button
                  type="button"
                  onClick={() => triggerRecheck(l)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> {tr("Vérifier sur le site source", "Check source page")}
                </button>
                <button
                  type="button"
                  disabled={!l.overdue && l.status !== "escalated"}
                  onClick={() => escalateToReport(l)}
                  title={
                    !l.overdue && l.status !== "escalated"
                      ? tr("Disponible après expiration du délai de 30 jours", "Enabled after the 30-day deadline expires")
                      : tr("Créer un dossier dans Signalements", "Create dossier in Reports")
                  }
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
                    l.overdue || l.status === "escalated"
                      ? "bg-rose-600 hover:bg-rose-700 text-white shadow-sm cursor-pointer"
                      : "bg-slate-200 text-slate-400 cursor-not-allowed"
                  }`}
                >
                  <AlertTriangle className="w-3.5 h-3.5" />
                  {tr("Escalader en Signalement", "Escalate to Report")}
                </button>
              </div>
            </div>
          </Card>
        ))}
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
