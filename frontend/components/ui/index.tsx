"use client";

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { CheckCircle2, AlertTriangle, Info, ShieldCheck, Copy, Check, X } from "lucide-react";
import { useI18n } from "@/lib/i18n";

/* ---------------- Toast Notification System ---------------- */
interface ToastMsg {
  id: number;
  text: string;
  tone: "success" | "error" | "info";
}

const ToastCtx = createContext<{ pushToast: (text: string, tone?: "success" | "error" | "info") => void }>({
  pushToast: () => {},
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastMsg[]>([]);

  const pushToast = (text: string, tone: "success" | "error" | "info" = "info") => {
    const id = Date.now();
    setToasts((prev) => [...prev, { id, text, tone }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3800);
  };

  return (
    <ToastCtx.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 end-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-center gap-2.5 px-4 py-3 rounded-xl shadow-lg border text-sm font-medium backdrop-blur-md transition-all ${
              t.tone === "success"
                ? "bg-emerald-950/95 text-emerald-100 border-emerald-700"
                : t.tone === "error"
                ? "bg-rose-950/95 text-rose-100 border-rose-700"
                : "bg-slate-900/95 text-slate-100 border-slate-700"
            }`}
          >
            {t.tone === "success" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : t.tone === "error" ? (
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            ) : (
              <Info className="w-4 h-4 text-indigo-400 shrink-0" />
            )}
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export function useToast() {
  return useContext(ToastCtx);
}

/* ---------------- Themed Confirmation Modal System ---------------- */
export interface ConfirmOptions {
  title?: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "danger" | "primary";
}

type ConfirmFn = (options: ConfirmOptions | string) => Promise<boolean>;

const ConfirmCtx = createContext<ConfirmFn>(async () => false);

export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const { tr } = useI18n();
  const [active, setActive] = useState<ConfirmOptions | null>(null);
  const resolverRef = useRef<((value: boolean) => void) | null>(null);

  const settle = useCallback((result: boolean) => {
    const resolve = resolverRef.current;
    resolverRef.current = null;
    setActive(null);
    if (resolve) resolve(result);
  }, []);

  const confirm = useCallback<ConfirmFn>((opts) => {
    if (resolverRef.current) {
      resolverRef.current(false);
    }
    const normalized: ConfirmOptions = typeof opts === "string" ? { message: opts } : opts;
    setActive(normalized);
    return new Promise<boolean>((resolve) => {
      resolverRef.current = resolve;
    });
  }, []);

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") settle(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, settle]);

  const isDanger = (active?.tone ?? "danger") === "danger";

  return (
    <ConfirmCtx.Provider value={confirm}>
      {children}
      {active && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/75 backdrop-blur-sm animate-fade-in"
          onClick={() => settle(false)}
        >
          <div
            className="w-full max-w-md rounded-2xl border-2 border-slate-900 dark:border-slate-600 bg-white dark:bg-[#111827] text-slate-900 dark:text-slate-100 shadow-[0_24px_60px_-10px_rgba(0,0,0,0.65)] overflow-hidden transition-all"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-6 space-y-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3.5">
                  <div
                    className={`w-11 h-11 rounded-xl flex items-center justify-center shrink-0 border-2 ${
                      isDanger
                        ? "bg-rose-50 dark:bg-rose-950/70 border-rose-200 dark:border-rose-700 text-rose-600 dark:text-rose-400"
                        : "bg-emerald-50 dark:bg-emerald-950/70 border-emerald-200 dark:border-emerald-700 text-emerald-700 dark:text-emerald-400"
                    }`}
                  >
                    <AlertTriangle className="w-5 h-5" />
                  </div>
                  <div className="space-y-1.5">
                    <h3 className="text-base font-extrabold leading-snug text-slate-900 dark:text-white">
                      {active.title ?? tr("Confirmer l'action", "Confirm Action")}
                    </h3>
                    <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                      {active.message}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => settle(false)}
                  aria-label={tr("Fermer", "Close")}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => settle(false)}
                  className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 text-sm font-semibold transition-colors cursor-pointer"
                >
                  {active.cancelLabel ?? tr("Annuler", "Cancel")}
                </button>
                <button
                  type="button"
                  onClick={() => settle(true)}
                  className={`text-sm font-bold px-4 py-2 rounded-xl transition-all cursor-pointer shadow-sm ${
                    isDanger
                      ? "bg-rose-600 hover:bg-rose-700 text-white"
                      : "bg-[#0f766e] hover:bg-teal-800 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950"
                  }`}
                >
                  {active.confirmLabel ?? (isDanger ? tr("Supprimer", "Delete") : tr("Confirmer", "Confirm"))}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </ConfirmCtx.Provider>
  );
}

export function useConfirm() {
  return useContext(ConfirmCtx);
}

/* ---------------- Card & Badges ---------------- */
export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`bg-white dark:bg-[#111827] rounded-2xl border border-slate-200/90 dark:border-slate-800 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all duration-200 ${className}`}
    >
      {children}
    </div>
  );
}

export function Badge({
  children,
  variant = "slate",
}: {
  children: React.ReactNode;
  variant?: "slate" | "indigo" | "emerald" | "amber" | "rose";
}) {
  const styles = {
    slate: "bg-slate-100 text-slate-700 border-slate-200",
    indigo: "bg-teal-50 text-teal-700 border-teal-200",
    emerald: "bg-emerald-50 text-emerald-700 border-emerald-200",
    amber: "bg-amber-50 text-amber-800 border-amber-200",
    rose: "bg-rose-50 text-rose-700 border-rose-200",
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${styles[variant]}`}>
      {children}
    </span>
  );
}

/* ---------------- Interactive Consent Switch ---------------- */
export function ConsentSwitch({
  checked,
  onChange,
  label,
  description,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  description?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-4 p-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-900/50 transition-colors">
      <div>
        <div className="text-sm font-semibold text-slate-900">{label}</div>
        {description && <p className="text-xs text-slate-600 mt-0.5">{description}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-teal-500 ${
          checked ? "bg-teal-600" : "bg-slate-300 dark:bg-slate-700"
        }`}
      >
        <span
          className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow transition ${
            checked ? "translate-x-5 rtl:-translate-x-5" : "translate-x-0"
          }`}
        />
      </button>
    </div>
  );
}

/* ---------------- Interactive Stepper ---------------- */
export function Stepper({
  steps,
  current,
}: {
  steps: string[];
  current: number;
}) {
  return (
    <ol className="flex flex-wrap items-center gap-2 sm:gap-4" aria-label="Progression">
      {steps.map((label, idx) => {
        const done = idx < current;
        const active = idx === current;
        return (
          <li key={label} className="flex items-center gap-2">
            <span
              className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold border transition-all ${
                done
                  ? "bg-emerald-600 text-white border-emerald-600"
                  : active
                  ? "bg-teal-600 text-white border-teal-600 ring-4 ring-teal-500/20"
                  : "bg-white text-slate-500 border-slate-300"
              }`}
            >
              {done ? "✓" : idx + 1}
            </span>
            <span className={`text-xs font-semibold ${active ? "text-slate-900" : "text-slate-500"}`}>
              {label}
            </span>
            {idx < steps.length - 1 && <span className="hidden sm:inline text-slate-300">—</span>}
          </li>
        );
      })}
    </ol>
  );
}

/* ---------------- Radial Risk Gauge (0-100) ---------------- */

export function RiskGauge({ score, label }: { score: number; label?: string }) {
  const { tr } = useI18n();
  const resolvedLabel = label || tr("Score de risque", "Risk score");
  const clamped = Math.max(0, Math.min(100, score));
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const color =
    clamped >= 75 ? "#e11d48" : clamped >= 50 ? "#ea580c" : clamped >= 25 ? "#d97706" : "#059669";

  return (
    <div className="flex items-center gap-4">
      <div className="relative w-28 h-28 flex items-center justify-center">
        <svg className="w-28 h-28 -rotate-90" viewBox="0 0 100 100">
          <circle cx="50" cy="50" r={radius} stroke="var(--pg-ring-track, #d9dfd6)" strokeWidth="10" fill="none" />
          <circle
            cx="50"
            cy="50"
            r={radius}
            stroke={color}
            strokeWidth="10"
            fill="none"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="transition-all duration-700"
          />
        </svg>
        <div className="absolute text-center">
          <div className="text-2xl font-extrabold text-slate-900">{Math.round(clamped)}</div>
          <div className="text-[10px] font-semibold text-slate-500">/ 100</div>
        </div>
      </div>
      <div>
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{resolvedLabel}</div>
        <div className="text-base font-bold mt-0.5" style={{ color }}>
          {clamped >= 75
            ? tr("Critique", "Critical")
            : clamped >= 50
            ? tr("Élevé", "High")
            : clamped >= 25
            ? tr("Modéré", "Moderate")
            : tr("Faible", "Low")}
        </div>
      </div>
    </div>
  );
}

/* ---------------- Evidence Panel (C1 / C2) ---------------- */
export function EvidencePanel({
  url,
  hash,
  timestamp,
  title = "Preuve cryptographique associée",
}: {
  url?: string;
  hash?: string;
  timestamp?: string;
  title?: string;
}) {
  const [copied, setCopied] = useState(false);

  const copyHash = () => {
    if (!hash) return;
    navigator.clipboard.writeText(hash);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="rounded-xl bg-slate-900 text-slate-100 p-4 space-y-2 border border-slate-800">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-indigo-300 flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4" />
          {title}
        </span>
        {timestamp && <span className="text-[11px] text-slate-400">{timestamp.slice(0, 19).replace("T", " ")}</span>}
      </div>
      {url && (
        <div className="text-xs text-slate-300 truncate">
          <span className="text-slate-500">URL : </span>
          {url}
        </div>
      )}
      {hash && (
        <div className="flex items-center justify-between gap-2 bg-slate-950 rounded-lg px-3 py-1.5 border border-slate-800">
          <code className="text-[11px] text-emerald-300 truncate">SHA-256: {hash}</code>
          <button
            type="button"
            onClick={copyHash}
            className="text-xs text-slate-300 hover:text-white inline-flex items-center gap-1 shrink-0"
            aria-label="Copier le hash SHA-256"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
          </button>
        </div>
      )}
    </div>
  );
}
