"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./espace.module.css";

export const PAGES_ESPACE = [
  { href: "/espace/tableau-de-bord", titre: "Tableau de bord" },
  { href: "/espace/donnees", titre: "Mes données exposées" },
  { href: "/espace/escroc", titre: "Ce qu'un escroc sait" },
  { href: "/espace/tableau", titre: "Tableau d'exposition" },
  { href: "/espace/risque", titre: "Mon risque" },
  { href: "/espace/actions", titre: "Plan d'action" },
  { href: "/espace/entrainement", titre: "Entraînement anti-arnaque" },
  { href: "/espace/verifier", titre: "Vérifier un message" },
  { href: "/espace/qualite", titre: "Qualité et preuves" },
] as const;

/** Menu latéral de l'espace d'analyse ; la page courante porte `aria-current`. */
export function NavigationEspace() {
  const chemin = usePathname();
  const sections = [
    { titre: "Comprendre mon exposition", pages: PAGES_ESPACE.slice(0, 5) },
    { titre: "Agir et s’entraîner", pages: PAGES_ESPACE.slice(5, 8) },
    { titre: "Sources", pages: PAGES_ESPACE.slice(8) },
  ];
  return (
    <nav className={styles.menu} aria-label="Espace d'analyse">
      {sections.map((section) => (
        <div key={section.titre} className={styles.menuGroupe}>
          <p>{section.titre}</p>
          <ul>
            {section.pages.map((page) => (
              <li key={page.href}>
                <Link href={page.href} aria-current={chemin === page.href ? "page" : undefined}>{page.titre}</Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}
