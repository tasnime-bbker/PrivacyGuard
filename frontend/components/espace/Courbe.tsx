import type { PointHistorique } from "../../src/api/analyseTypes";
import styles from "./espace.module.css";
import { dateCourte } from "./format";

const L = 520;
const H = 210;
const MARGE = 34;

/** Courbe du score (0-100) dans le temps. Une image décrite : chaque point est dans son nom. */
export function Courbe({ titre, points }: { titre: string; points: PointHistorique[] }) {
  const x = (i: number) => MARGE + (points.length > 1 ? (i * (L - 2 * MARGE)) / (points.length - 1) : (L - 2 * MARGE) / 2);
  const y = (v: number) => H - MARGE - (Math.max(0, Math.min(100, v)) / 100) * (H - 2 * MARGE);
  const description = `${titre} : ${points.map((p) => `${dateCourte(p.date)}, ${p.score}`).join(" ; ")}`;
  return (
    <svg className={styles.courbe} viewBox={`0 0 ${L} ${H}`} role="img" aria-label={description}>
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line x1={MARGE} x2={L - MARGE} y1={y(v)} y2={y(v)} className={styles.courbeGrille} />
          <text x={MARGE - 8} y={y(v) + 4} textAnchor="end" className={styles.courbeAxe}>{v}</text>
        </g>
      ))}
      <polyline className={styles.courbeLigne} points={points.map((p, i) => `${x(i)},${y(p.score)}`).join(" ")} />
      {points.map((p, i) => (
        <g key={`${p.date}-${i}`}>
          <circle cx={x(i)} cy={y(p.score)} r={5} className={styles.courbePoint} />
          <text x={x(i)} y={y(p.score) - 12} textAnchor="middle" className={styles.courbeValeur}>{p.score}</text>
          <text x={x(i)} y={H - 10} textAnchor="middle" className={styles.courbeAxe}>{dateCourte(p.date)}</text>
        </g>
      ))}
    </svg>
  );
}
