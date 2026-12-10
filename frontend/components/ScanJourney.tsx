"use client";

import { Check } from "lucide-react";
import { useI18n } from "@/lib/i18n";

const steps = [
  { key: "details", fr: "Identité", en: "Details" },
  { key: "profiles", fr: "Profils", en: "Profiles" },
  { key: "results", fr: "Résultats", en: "Results" },
] as const;

export function ScanJourney({ current }: { current: (typeof steps)[number]["key"] }) {
  const { tr } = useI18n();
  const position = steps.findIndex((step) => step.key === current);
  return (
    <ol className="scan-journey" aria-label={tr("Étapes de la recherche", "Scan steps")}>
      {steps.map((step, index) => (
        <li key={step.key} data-step={index < position ? "done" : index === position ? "current" : "next"}
          aria-current={index === position ? "step" : undefined}>
          <span className="scan-journey-marker" aria-hidden="true">{index < position ? <Check size={13} /> : index + 1}</span>
          {tr(step.fr, step.en)}
        </li>
      ))}
    </ol>
  );
}
