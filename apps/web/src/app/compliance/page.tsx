"use client";

import React, { useEffect, useState } from "react";
import { Scale, CheckCircle2, Clock, FileCheck2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { Badge, Card, useToast } from "@/components/ui";

interface ComplianceOverview {
  no_real_data_before_gate_ok: boolean;
  simulation_ethics_signed: boolean;
  gates: Array<{
    id: string;
    title: string;
    owner: string;
    status: string;
    signed_by: string;
    signed_at: string | null;
    artifact_path: string;
    notes: string;
  }>;
  processing_register: Array<{
    id: string;
    module: string;
    purpose: string;
    legal_basis: string;
    data_categories: string;
    retention: string;
  }>;
  legal_mapping: Array<{
    framework: string;
    articles: string;
    status: string;
  }>;
}

export default function CompliancePage() {
  const { pushToast } = useToast();
  const [data, setData] = useState<ComplianceOverview | null>(null);
  const [signerName, setSignerName] = useState("Encadrant PFE / Supervisor");

  const load = async () => {
    const res = await apiFetch<ComplianceOverview>("/api/v1/compliance/overview");
    setData(res);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const signGate = async (gateId: string) => {
    try {
      await apiFetch(`/api/v1/compliance/gates/${gateId}/sign`, {
        method: "POST",
        body: JSON.stringify({ signer_name: signerName, status: "signed" }),
      });
      pushToast(`Gate ${gateId} signé avec succès`, "success");
      await load();
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Connectez-vous pour signer", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <Scale className="w-6 h-6 text-indigo-600" />
            C8 — Éthique, DPIA, Registre & Gouvernance Légale
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            Contrôle « No real data before the gate », protocole simulation FR-P15, registre Spec 2.2 et cartographie légale.
          </p>
        </div>

        {data && (
          <Badge variant={data.no_real_data_before_gate_ok ? "emerald" : "rose"}>
            {data.no_real_data_before_gate_ok
              ? "Contrôle Sprint Review : Gates G1–G4 validés"
              : "Gates préliminaires requis"}
          </Badge>
        )}
      </div>

      {/* Phase-0 & Ethics Gates */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-bold text-lg text-slate-900">Gates Éthiques & Conformité (G1–G10)</h3>
          <div className="flex items-center gap-2">
            <label className="text-xs font-semibold text-slate-600">Signataire :</label>
            <input
              type="text"
              value={signerName}
              onChange={(e) => setSignerName(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-slate-300 text-xs"
            />
          </div>
        </div>

        <div className="divide-y divide-slate-100">
          {data?.gates.map((g) => (
            <div key={g.id} className="py-3.5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">{g.id}</span>
                  <span className="font-semibold text-sm text-slate-900">{g.title}</span>
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Artefact : <code>{g.artifact_path}</code> • {g.notes}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={g.status === "signed" || g.status === "verified" ? "emerald" : "amber"}>
                  {g.status === "signed" || g.status === "verified" ? (
                    <CheckCircle2 className="w-3.5 h-3.5" />
                  ) : (
                    <Clock className="w-3.5 h-3.5" />
                  )}
                  {g.status} {g.signed_by ? `(${g.signed_by})` : ""}
                </Badge>
                {g.status !== "signed" && (
                  <button
                    onClick={() => signGate(g.id)}
                    className="px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                  >
                    Signer
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>

      {/* Processing Register (Spec 2.2) */}
      <Card className="p-6 space-y-4">
        <h3 className="font-bold text-lg text-slate-900 flex items-center gap-2">
          <FileCheck2 className="w-5 h-5 text-emerald-600" />
          Registre des traitements simplifié (Spec Section 2.2)
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-start">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="p-2.5">ID</th>
                <th className="p-2.5">Module</th>
                <th className="p-2.5">Finalité</th>
                <th className="p-2.5">Base légale</th>
                <th className="p-2.5">Données traitées</th>
                <th className="p-2.5">Conservation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data?.processing_register.map((row) => (
                <tr key={row.id}>
                  <td className="p-2.5 font-mono font-bold">{row.id}</td>
                  <td className="p-2.5 font-semibold">{row.module}</td>
                  <td className="p-2.5">{row.purpose}</td>
                  <td className="p-2.5">{row.legal_basis}</td>
                  <td className="p-2.5 text-slate-600">{row.data_categories}</td>
                  <td className="p-2.5 text-slate-600">{row.retention}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Legal Mapping */}
      <Card className="p-6 space-y-3">
        <h3 className="font-bold text-lg text-slate-900">Cartographie Juridique & Conformité</h3>
        <div className="grid md:grid-cols-2 gap-3">
          {data?.legal_mapping.map((lm) => (
            <div key={lm.framework} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70">
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-slate-900">{lm.framework}</span>
                <Badge variant="emerald">{lm.status}</Badge>
              </div>
              <p className="text-xs text-slate-600 mt-1">{lm.articles}</p>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
