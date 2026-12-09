import type { ReactNode } from "react";
import styles from "./espace.module.css";

export type Aide = { titre: string; etapes: ReactNode[]; fermee?: boolean };

/** En-tête d'une page de l'espace : titre, sous-titre et aide « Que faire sur cette page ? ». */
export function EnTetePage({ titre, sousTitre, aide }: { titre: string; sousTitre: string; aide: Aide }) {
  return (
    <>
      <header className={styles.entete}>
        <h1>{titre}</h1>
        <p>{sousTitre}</p>
      </header>
      <details className={styles.aide} open={!aide.fermee}>
        <summary>{aide.titre}</summary>
        <ol>{aide.etapes.map((etape, i) => <li key={i}>{etape}</li>)}</ol>
      </details>
    </>
  );
}
