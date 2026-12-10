"use client";

import { useState } from "react";
import Image from "next/image";
import { Camera, ContactRound, Globe2 } from "lucide-react";
import { useI18n } from "@/lib/i18n";

const traces = [
  {
    key: "profile",
    icon: ContactRound,
    label: ["Profil", "Profile"],
    source: ["Réseau professionnel", "Professional network"],
    value: ["Camille Martin", "Camille Martin"],
    context: ["Un profil public peut révéler où vous habitez ou qui sont vos amis.", "A public profile can reveal where you live or who your friends are."],
  },
  {
    key: "directory",
    icon: Globe2,
    label: ["Annuaire", "Directory"],
    source: ["Annuaire public", "Public directory"],
    value: ["camille@exemple.test", "camille@example.test"],
    context: ["Une adresse publiée reste souvent visible après votre départ.", "A listed email can remain visible after you leave."],
  },
  {
    key: "photo",
    icon: Camera,
    label: ["Photo", "Photo"],
    source: ["Publication indexée", "Indexed post"],
    value: ["Camille identifiée", "Camille tagged"],
    context: ["On peut vous retrouver dans une photo publiée par quelqu’un d’autre.", "Someone can find you in a photo posted by another person."],
  },
] as const;

export function ExposureSample() {
  const { tr } = useI18n();
  const [selected, setSelected] = useState(0);
  const trace = traces[selected];

  return (
    <section className="exposure-sample" aria-labelledby="sample-label">
      <div className="sample-caption">
        <span id="sample-label">{tr("Explorez les traces", "Explore the traces")}</span>
        <span>{tr("Exemple fictif", "Fictional example")}</span>
      </div>
      <div className="sample-scene">
        {/* Photo by Mark Grant. https://unsplash.com/photos/jhl0kmcBVD4 · https://unsplash.com/license */}
        <Image src="/trace-crossing.webp" alt="" fill priority unoptimized />
        <div className="sample-reticle" aria-hidden="true" />
        <div className="sample-hotspots" role="group" aria-label={tr("Choisir une trace", "Choose a trace")}>
          {traces.map(({ key, label, icon: Icon }, index) => (
            <button key={key} data-trace={key} type="button" aria-pressed={index === selected}
              aria-controls="sample-detail" onClick={() => setSelected(index)}>
              <Icon size={15} aria-hidden="true" />{tr(label[0], label[1])}
            </button>
          ))}
        </div>
      </div>
      <div className="sample-readout" id="sample-detail" aria-live="polite" aria-atomic="true">
        <div key={trace.key} className="sample-detail">
          <div>
            <p className="sample-source">{tr(trace.source[0], trace.source[1])}</p>
            <p className="sample-value">{tr(trace.value[0], trace.value[1])}</p>
          </div>
          <p className="sample-context">{tr(trace.context[0], trace.context[1])}</p>
        </div>
      </div>
    </section>
  );
}
