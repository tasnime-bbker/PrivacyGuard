import type { Niveau } from "../../src/api/analyseTypes";
import styles from "./espace.module.css";
import { libelle } from "./libelles";

/** Niveau d'un score 0-100 : mêmes seuils que `risk_level_for` du backend. */
export function niveauDuScore(score: number): Niveau {
  if (score >= 75) return "critical";
  if (score >= 50) return "high";
  if (score >= 25) return "medium";
  return "low";
}

const borne = (score: number) => Math.max(0, Math.min(100, Math.round(score)));

// Demi-cercle de rayon 80 centré en (100, 100) : de 180° (gauche) à 0° (droite).
function arc(fraction: number): string {
  const angle = Math.PI * (1 - fraction);
  const x = 100 + 80 * Math.cos(angle);
  const y = 100 - 80 * Math.sin(angle);
  return `M 20 100 A 80 80 0 0 1 ${x.toFixed(2)} ${y.toFixed(2)}`;
}

/** Jauge demi-cercle (score 0-100). Lue comme un `meter` par les lecteurs d'écran. */
export function Jauge({ score, libelle: nom }: { score: number; libelle: string }) {
  const valeur = borne(score);
  const niveau = niveauDuScore(valeur);
  const texteNiveau = libelle("niveau", niveau);
  return (
    <div className={styles.jauge} role="meter" aria-label={nom} aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={valeur} aria-valuetext={`${valeur} sur 100, ${texteNiveau.toLowerCase()}`} data-ton={niveau}>
      <svg viewBox="0 0 200 120" aria-hidden="true" focusable="false">
        <path d={arc(1)} className={styles.jaugeFond} />
        {valeur > 0 && <path d={arc(valeur / 100)} className={styles.jaugeValeur} />}
      </svg>
      <span className={styles.jaugeScore} aria-hidden="true">{valeur}</span>
      <span className={styles.jaugeNiveau} aria-hidden="true">{texteNiveau}</span>
    </div>
  );
}
