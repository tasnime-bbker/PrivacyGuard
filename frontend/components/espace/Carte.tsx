import { useId, type ReactNode } from "react";
import styles from "./espace.module.css";

/** Carte : une région nommée par son seul titre, avec une note facultative à droite. */
export function Carte({ titre, note, children }: { titre: string; note?: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <section className={styles.carte} aria-labelledby={id}>
      <div className={styles.carteTitre}>
        <h2 id={id}>{titre}</h2>
        {note !== undefined && <small>{note}</small>}
      </div>
      {children}
    </section>
  );
}
