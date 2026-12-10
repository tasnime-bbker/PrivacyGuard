"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowRight, ChevronRight, GraduationCap, MessageSquareWarning, ScanSearch } from "lucide-react";
import { useI18n } from "@/lib/i18n";

const tools = [
  {
    key: "exposure", href: "/check", icon: ScanSearch,
    category: ["Exposition", "Exposure"],
    title: ["Vérifier mon exposition", "Check my exposure"],
    description: ["Repérez les profils et les pages publiques qui vous mentionnent.", "Find public profiles and pages that mention you."],
    action: ["Démarrer la vérification", "Start a self-check"],
    links: [
      ["/tools#password-check", "Vérifier un mot de passe", "Check a password"],
      ["/espace/tableau-de-bord", "Espace d’analyse", "Analysis workspace"],
      ["/letters", "Préparer une demande d’effacement", "Prepare a removal request"],
      ["/reports", "Préparer un signalement", "Prepare a report"],
    ],
  },
  {
    key: "inspect", href: "/fraud", icon: MessageSquareWarning,
    category: ["Inspection", "Inspection"],
    title: ["Vérifier un message", "Inspect a message"],
    description: ["Collez un e-mail, un SMS ou un lien suspect pour repérer les signes d’arnaque.", "Paste an email, text, or suspicious link to check for signs of a scam."],
    action: ["Ouvrir l’inspecteur", "Open the inspector"],
    links: [
      ["/tools#message-inspection", "Vérification rapide", "Quick message check"],
      ["/forms", "Vérifier un formulaire", "Inspect a form"],
    ],
  },
  {
    key: "learn", href: "/tutor", icon: GraduationCap,
    category: ["Entraînement", "Training"],
    title: ["Leçons et exercices", "Learn and practise"],
    description: ["Repérez les indices de phishing dans des messages fictifs.", "Learn to spot phishing clues in fictional messages."],
    action: ["Explorer les leçons", "Browse lessons"],
    links: [
      ["/tutor?tab=training", "Exercices de phishing", "Phishing practice"],
      ["/espace/verifier", "Vérifier un message de simulation", "Review a simulation message"],
      ["/compliance", "Confidentialité et conformité", "Privacy and compliance"],
    ],
  },
] as const;

export function ToolDirectory({ expanded = false, guest = false }: { expanded?: boolean; guest?: boolean }) {
  const { tr } = useI18n();
  const [selected, setSelected] = useState(0);

  return (
    <div className={expanded ? "tool-directory tool-directory-expanded" : "tool-directory"}>
      {!expanded && (
        <div className="tool-chooser" role="group" aria-label={tr("Choisir une catégorie", "Choose a category")}>
          {tools.map(({ key, category, icon: Icon }, index) => (
            <button key={key} type="button" aria-pressed={selected === index} aria-controls="tool-launch-panel"
              onClick={() => setSelected(index)}>
              <Icon size={20} aria-hidden="true" />
              {tr(category[0], category[1])}
              <ChevronRight size={16} aria-hidden="true" />
            </button>
          ))}
        </div>
      )}
      <div className="tool-panels" id={expanded ? undefined : "tool-launch-panel"}>
        {(expanded ? tools : [tools[selected]]).map((tool) => {
          const href = guest && tool.key === "exposure" ? "/?next=%2Fcheck#auth-panel" : tool.href;
          const Heading = expanded ? "h2" : "h3";
          const Icon = tool.icon;
          return (
            <section className="tool-entry" key={tool.key} aria-labelledby={`tool-title-${tool.key}`}>
              <div className="tool-entry-main">
                {expanded && <Icon size={23} className="tool-directory-icon" aria-hidden="true" />}
                <Heading id={`tool-title-${tool.key}`}>{tr(tool.title[0], tool.title[1])}</Heading>
                <p>{tr(tool.description[0], tool.description[1])}</p>
                <Link href={href} className="pg-button">
                  {tr(tool.action[0], tool.action[1])}<ArrowRight size={17} aria-hidden="true" />
                </Link>
              </div>
              <ul>
                {tool.links.map(([path, fr, en]) => (
                  <li key={path}><Link href={path}>{tr(fr, en)}<ArrowRight size={16} aria-hidden="true" /></Link></li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}
