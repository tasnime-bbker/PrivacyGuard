import type { ReactNode } from "react";
import type { Niveau } from "../../src/api/analyseTypes";
import styles from "./espace.module.css";
import { libelle } from "./libelles";

export type Ton = Niveau | "neutral" | "brand";

/** Pastille colorée. Le texte porte le sens : la couleur ne fait que le souligner. */
export function Badge({ ton, children }: { ton: Ton; children: ReactNode }) {
  return <span className={styles.badge} data-ton={ton}>{children}</span>;
}

export function BadgeNiveau({ niveau }: { niveau: Niveau }) {
  return <Badge ton={niveau}>{libelle("niveau", niveau)}</Badge>;
}
