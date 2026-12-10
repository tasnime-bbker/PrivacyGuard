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
] as const;

/** Pied de l'espace : « Qualité et preuves » n'est pas une page pour l'utilisateur final,
 *  elle reste accessible par son adresse et par ce lien discret. */
export function PiedEspace() {
  return (
    <footer className={styles.pied}>
      <Link href="/espace/qualite">Qualité et preuves</Link>
    </footer>
  );
}

/** Menu latéral de l'espace d'analyse ; la page courante porte `aria-current`. */
export function NavigationEspace() {
  const chemin = usePathname();
  return (
    <nav className={styles.menu} aria-label="Espace d'analyse">
      <ul>
        {PAGES_ESPACE.map((page) => (
          <li key={page.href}>
            <Link href={page.href} aria-current={chemin === page.href ? "page" : undefined}>{page.titre}</Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
