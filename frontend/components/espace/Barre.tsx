import type { Ton } from "./Badge";
import styles from "./espace.module.css";

/** Barre horizontale libellée (ligne « libellé | barre | valeur »). */
export function Barre({ libelle, valeur, max = 100, affichage, ton = "brand" }: {
  libelle: string;
  valeur: number;
  max?: number;
  affichage?: string;
  ton?: Ton;
}) {
  const part = max > 0 ? Math.max(0, Math.min(1, valeur / max)) : 0;
  const texte = affichage ?? String(Math.round(valeur));
  return (
    <div className={styles.barreLigne}>
      <span className={styles.barreLibelle} aria-hidden="true">{libelle}</span>
      <div className={styles.barre} role="meter" aria-label={libelle} aria-valuemin={0} aria-valuemax={max}
        aria-valuenow={valeur} aria-valuetext={texte}>
        <span className={styles.barreRemplie} data-ton={ton} style={{ width: `${part * 100}%` }} />
      </div>
      <span className={styles.barreValeur} aria-hidden="true">{texte}</span>
    </div>
  );
}
