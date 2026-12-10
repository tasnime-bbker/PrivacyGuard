"use client";

import { Check, ScanLine, Search } from "lucide-react";
import { useState } from "react";
import { useI18n } from "@/lib/i18n";

export function MessageDrill() {
  const { tr } = useI18n();
  const [clue, setClue] = useState<"name" | "sender" | null>(null);

  const feedback = clue === "name"
    ? tr("Un escroc peut trouver votre prénom sur un profil public. Vérifiez l’expéditeur.",
        "A scammer can find your first name on a public profile. Check the sender.")
    : clue === "sender"
      ? tr("Vérifiez la livraison dans l’application officielle du transporteur.",
          "Check the delivery in the carrier’s official app.")
      : tr("Sélectionnez le prénom ou l’expéditeur.", "Select the first name or the sender.");
  const FeedbackIcon = clue === "sender" ? Check : Search;

  return (
    <section className="message-drill" data-clue={clue ?? undefined} aria-labelledby="message-drill-title">
      <header>
        <ScanLine size={23} aria-hidden="true" />
        <h3 id="message-drill-title">{tr("Inspectez ce SMS", "Inspect this text")}</h3>
      </header>
      <figure className="drill-message">
        <figcaption>{tr("SMS fictif", "Fictional text")}</figcaption>
        <div className="drill-sender">
          {tr("De", "From")}
          <button type="button" aria-pressed={clue === "sender"} aria-controls="drill-feedback"
            aria-label={tr("Examiner l’expéditeur Service Livraison", "Inspect the sender Parcel Support")}
            onClick={() => setClue("sender")}>
            {tr("Service Livraison", "Parcel Support")}
          </button>
        </div>
        <p>
          <button type="button" aria-pressed={clue === "name"} aria-controls="drill-feedback"
            aria-label={tr("Examiner le prénom Camille", "Inspect the first name Camille")}
            onClick={() => setClue("name")}>Camille</button>
          {tr(", votre colis est en attente. Pouvez-vous confirmer votre adresse ?",
              ", your parcel is on hold. Can you confirm your address?")}
        </p>
      </figure>
      <div id="drill-feedback" className="drill-feedback" role="status" data-choice={clue || "none"}>
        <FeedbackIcon size={17} aria-hidden="true" />
        <p key={clue || "initial"}>{feedback}</p>
      </div>
    </section>
  );
}
