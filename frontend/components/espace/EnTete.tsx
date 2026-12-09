import type { ReactNode } from "react";
import styles from "./espace.module.css";

/** `fermee` est conservé pour compatibilité : l'aide est toujours repliée au départ. */
export type Aide = { titre: string; etapes: ReactNode[]; fermee?: boolean };

/** En-tête d'une page : titre, une ligne d'aide, puis « Que faire sur cette page ? » replié. */
export function EnTetePage({ titre, sousTitre, aide }: { titre: string; sousTitre: string; aide: Aide }) {
  return (
    <>
      <header className={styles.entete}>
        <h1>{titre}</h1>
        <p>{sousTitre}</p>
      </header>
      <details className={styles.aide}>
        <summary>{aide.titre}</summary>
        <ol>{aide.etapes.map((etape, i) => <li key={i}>{etape}</li>)}</ol>
      </details>
    </>
  );
}
