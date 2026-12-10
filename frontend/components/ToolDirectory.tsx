"use client";

import Link from "next/link";
import { ArrowRight, GraduationCap, MessageSquareWarning, ScanSearch } from "lucide-react";
import { useI18n } from "@/lib/i18n";

const tools = [
  {
    key: "exposure", href: "/check", icon: ScanSearch,
    title: ["Vérifier mon exposition", "Check my exposure"],
    links: [
      ["/tools#password-check", "Vérifier un mot de passe", "Check a password"],
      ["/espace/tableau-de-bord", "Espace d’analyse", "Analysis workspace"],
      ["/espace/risque", "Mon risque", "My risk"],
      ["/letters", "Préparer une demande d’effacement", "Prepare a removal request"],
      ["/reports", "Préparer un signalement", "Prepare a report"],
    ],
  },
  {
    key: "inspect", href: "/fraud", icon: MessageSquareWarning,
    title: ["Inspecter un message", "Inspect a message"],
    links: [
      ["/tools#message-inspection", "Vérification rapide", "Quick message check"],
      ["/forms", "Vérifier un formulaire", "Inspect a form"],
    ],
  },
  {
    key: "learn", href: "/tutor?tab=training", icon: GraduationCap,
    title: ["S’entraîner au phishing", "Practise spotting phishing"],
    links: [
      ["/tutor", "Catalogue des leçons", "Lesson catalogue"],
      ["/espace/verifier", "Vérifier un message de simulation", "Review a simulation message"],
      ["/compliance", "Confidentialité et conformité", "Privacy and compliance"],
    ],
  },
] as const;

export function ToolDirectory({ expanded = false, guest = false, showResults = false }: {
  expanded?: boolean;
  guest?: boolean;
  showResults?: boolean;
}) {
  const { tr } = useI18n();

  return (
    <div className={expanded ? "tool-directory tool-directory-expanded" : "tool-directory"}>
      {tools.map(({ key, title, icon: Icon, href, links }) => {
        const destination = guest ? `/?next=${encodeURIComponent(href)}#auth-panel` : href;
        const shortcuts = showResults && key === "exposure"
          ? [["/results", "Voir mes résultats", "View my results"], ...links]
          : links;
        return (
          <div className="tool-entry" data-tool={key} key={key}>
            <Link href={destination} className="tool-launch">
              <span className="tool-launch-icon"><Icon size={23} aria-hidden="true" /></span>
              <span>{tr(title[0], title[1])}</span>
              <ArrowRight className="tool-launch-arrow" size={20} aria-hidden="true" />
            </Link>
            {expanded && (
              <ul>
                {shortcuts.map(([path, fr, en]) => (
                  <li key={path}><Link href={path}>{tr(fr, en)}<ArrowRight size={16} aria-hidden="true" /></Link></li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
    </div>
  );
}
