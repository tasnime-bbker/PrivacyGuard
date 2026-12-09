import type { Fiche } from "../../src/api/analyseTypes";
import styles from "./espace.module.css";
import { nomSite } from "./format";
import { libelle } from "./libelles";

type Noeud = Fiche["graphe"]["noeuds"][number];

/** Libellé français d'un nœud : « email » → « E-mail », « centre_interet:sport » → « Centre d'intérêt : Sport ». */
export function libelleNoeud(noeud: Noeud): string {
  if (noeud.type === "relation") return libelle("relation", noeud.libelle);
  if (noeud.type === "source") return nomSite(noeud.libelle);
  if (noeud.type !== "attribut") return noeud.libelle;
  const [type, detail] = noeud.libelle.split(":");
  const nom = libelle("attribut", type);
  if (!detail) return nom;
  return `${nom} : ${libelle(type === "centre_interet" ? "interet" : "service", detail)}`;
}

/** Ce qui est relié à l'utilisateur, avec les sites où chaque attribut a été trouvé. */
export function liensDeLaFiche(fiche: Fiche): { noeud: Noeud; sources: Noeud[] }[] {
  const parId = new Map(fiche.graphe.noeuds.map((n) => [n.id, n]));
  const centre = fiche.graphe.noeuds.find((n) => n.type === "utilisateur");
  if (!centre) return [];
  return fiche.graphe.aretes
    .filter((a) => a.source === centre.id && parId.has(a.cible))
    .map((a) => {
      const noeud = parId.get(a.cible) as Noeud;
      const sources = fiche.graphe.aretes
        .filter((s) => s.source === noeud.id && s.type === "trouve_sur")
        .map((s) => parId.get(s.cible))
        .filter((s): s is Noeud => s !== undefined);
      return { noeud, sources };
    });
}

const LARGEUR_LIGNE = 20;

/** Coupe une étiquette en lignes courtes, sans rien en retirer (aucune coupure « … »). */
export function lignesEtiquette(texte: string, max = LARGEUR_LIGNE): string[] {
  const morceaux = texte.split(" ").flatMap((mot) => {
    if (mot.length <= max) return [mot];
    const parts: string[] = [];
    for (let i = 0; i < mot.length; i += max) parts.push(mot.slice(i, i + max));
    return parts;
  });
  const lignes: string[] = [];
  for (const m of morceaux) {
    const derniere = lignes[lignes.length - 1];
    if (derniere !== undefined && `${derniere} ${m}`.length <= max) lignes[lignes.length - 1] = `${derniere} ${m}`;
    else lignes.push(m);
  }
  return lignes;
}

function Etiquette({ texte }: { texte: string }) {
  const lignes = lignesEtiquette(texte);
  const largeur = Math.max(...lignes.map((l) => l.length)) * 7 + 22;
  const hauteur = lignes.length * 15 + 13;
  return (
    <>
      <title>{texte}</title>
      <rect x={-largeur / 2} y={-hauteur / 2} width={largeur} height={hauteur} rx={12} />
      <text textAnchor="middle" y={-((lignes.length - 1) * 15) / 2 + 4}>
        {lignes.map((l, i) => <tspan key={i} x={0} dy={i === 0 ? 0 : 15}>{l}</tspan>)}
      </text>
    </>
  );
}

/** Carte des liens : « Vous » au centre, ce qui est visible autour, les sites en périphérie. */
export function GrapheFiche({ fiche }: { fiche: Fiche }) {
  const liens = liensDeLaFiche(fiche);
  const sources = [...new Map(liens.flatMap((l) => l.sources).map((s) => [s.id, s])).values()];
  const position = (i: number, total: number, rayon: number, decalage = 0) => {
    const angle = ((i + decalage) / Math.max(total, 1)) * 2 * Math.PI - Math.PI / 2;
    return { x: Math.cos(angle) * rayon * 1.5, y: Math.sin(angle) * rayon };
  };
  const pos = new Map<string, { x: number; y: number }>();
  liens.forEach((l, i) => pos.set(l.noeud.id, position(i, liens.length, 95)));
  sources.forEach((s, i) => pos.set(s.id, position(i, sources.length, 175, 0.5)));
  const description = `Vous, relié à ${liens.length} élément${liens.length > 1 ? "s" : ""}`
    + (sources.length ? `, trouvés sur ${sources.length} site${sources.length > 1 ? "s" : ""}` : "");

  return (
    <>
      <svg className={styles.graphe} viewBox="-360 -215 720 430" role="img" aria-label={description}>
        {liens.flatMap((l) => l.sources.map((s) => {
          const a = pos.get(l.noeud.id)!;
          const b = pos.get(s.id)!;
          return <line key={`${l.noeud.id}-${s.id}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={styles.grapheLienSource} />;
        }))}
        {liens.map((l) => {
          const p = pos.get(l.noeud.id)!;
          return <line key={l.noeud.id} x1={0} y1={0} x2={p.x} y2={p.y} className={styles.grapheLien} />;
        })}
        <circle r={32} className={styles.grapheCentre} />
        <text y={5} textAnchor="middle" className={styles.grapheCentreTexte}>Vous</text>
        {[...liens.map((l) => l.noeud), ...sources].map((n) => {
          const p = pos.get(n.id)!;
          return (
            <g key={n.id} transform={`translate(${p.x} ${p.y})`} data-type={n.type} className={styles.grapheNoeud}>
              <Etiquette texte={libelleNoeud(n)} />
            </g>
          );
        })}
      </svg>
      <ul className={styles.masque} aria-label="Liens de la carte">
        {liens.map((l) => (
          <li key={l.noeud.id}>
            {libelleNoeud(l.noeud) + (l.sources.length ? ` — trouvé sur ${l.sources.map(libelleNoeud).join(", ")}` : "")}
          </li>
        ))}
      </ul>
    </>
  );
}
