import type { CSSProperties, ReactNode } from "react";
import styles from "./espace.module.css";

// Rendu Markdown minimal et SÛR pour les rapports de mesure : titres, paragraphes, listes,
// tableaux, citations, code, gras, italique et liens. Tout est construit en éléments React :
// le HTML du texte reste du texte (aucun `dangerouslySetInnerHTML`), et seuls les liens
// http(s) ou internes deviennent cliquables.

type Alignement = CSSProperties["textAlign"];

type Bloc =
  | { type: "titre"; niveau: number; texte: string }
  | { type: "paragraphe"; texte: string }
  | { type: "liste"; ordonnee: boolean; elements: string[] }
  | { type: "tableau"; entetes: string[]; alignements: Alignement[]; lignes: string[][] }
  | { type: "code"; texte: string }
  | { type: "citation"; texte: string }
  | { type: "separateur" };

const TITRE = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const PUCE = /^\s*[-*+]\s+(.*)$/;
const NUMERO = /^\s*\d+[.)]\s+(.*)$/;
const SEPARATEUR_TABLEAU = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
const SEPARATEUR = /^\s*([-*_])(\s*\1){2,}\s*$/;

function cellules(ligne: string): string[] {
  const t = ligne.trim().replace(/^\|/, "").replace(/\|$/, "");
  return t.split("|").map((c) => c.trim());
}

function alignement(cellule: string): Alignement {
  const g = cellule.startsWith(":");
  const d = cellule.endsWith(":");
  return g && d ? "center" : d ? "right" : undefined;
}

export function analyserMarkdown(texte: string): Bloc[] {
  const lignes = texte.replace(/\r\n?/g, "\n").split("\n");
  const blocs: Bloc[] = [];
  let i = 0;
  const special = (l: string, suivante?: string) => l.trim() === "" || TITRE.test(l) || PUCE.test(l)
    || NUMERO.test(l) || l.trimStart().startsWith("```") || l.trimStart().startsWith(">") || SEPARATEUR.test(l)
    || (l.includes("|") && suivante !== undefined && SEPARATEUR_TABLEAU.test(suivante));

  while (i < lignes.length) {
    const ligne = lignes[i];
    if (ligne.trim() === "") { i += 1; continue; }
    if (ligne.trimStart().startsWith("```")) {
      const contenu: string[] = [];
      i += 1;
      while (i < lignes.length && !lignes[i].trimStart().startsWith("```")) contenu.push(lignes[i++]);
      i += 1;
      blocs.push({ type: "code", texte: contenu.join("\n") });
      continue;
    }
    const titre = TITRE.exec(ligne);
    if (titre) { blocs.push({ type: "titre", niveau: titre[1].length, texte: titre[2] }); i += 1; continue; }
    if (SEPARATEUR.test(ligne)) { blocs.push({ type: "separateur" }); i += 1; continue; }
    if (ligne.includes("|") && i + 1 < lignes.length && SEPARATEUR_TABLEAU.test(lignes[i + 1])) {
      const entetes = cellules(ligne);
      const alignements = cellules(lignes[i + 1]).map(alignement);
      const corps: string[][] = [];
      i += 2;
      while (i < lignes.length && lignes[i].includes("|") && lignes[i].trim() !== "") corps.push(cellules(lignes[i++]));
      blocs.push({ type: "tableau", entetes, alignements, lignes: corps });
      continue;
    }
    if (PUCE.test(ligne) || NUMERO.test(ligne)) {
      const ordonnee = NUMERO.test(ligne);
      const motif = ordonnee ? NUMERO : PUCE;
      const elements: string[] = [];
      while (i < lignes.length && motif.test(lignes[i])) elements.push((motif.exec(lignes[i++]) as RegExpExecArray)[1]);
      blocs.push({ type: "liste", ordonnee, elements });
      continue;
    }
    if (ligne.trimStart().startsWith(">")) {
      const contenu: string[] = [];
      while (i < lignes.length && lignes[i].trimStart().startsWith(">")) contenu.push(lignes[i++].trimStart().replace(/^>\s?/, ""));
      blocs.push({ type: "citation", texte: contenu.join(" ") });
      continue;
    }
    const contenu = [ligne.trim()];
    i += 1;
    while (i < lignes.length && !special(lignes[i], lignes[i + 1])) contenu.push(lignes[i++].trim());
    blocs.push({ type: "paragraphe", texte: contenu.join(" ") });
  }
  return blocs;
}

// `_` n'est un italique qu'entre deux mots : « nom_de_fichier » reste tel quel.
const EN_LIGNE = /(`[^`]+`)|(\*\*[^*]+\*\*|(?<!\w)__[^_]+__(?!\w))|(\*[^*\s][^*]*\*|(?<!\w)_[^_\s][^_]*_(?!\w))|(\[[^\]]+\]\([^)\s]+\))/g;

function lienSur(href: string): boolean {
  return /^https?:\/\//i.test(href) || (href.startsWith("/") && !href.startsWith("//"));
}

/** Gras, italique, code et liens à l'intérieur d'une ligne. */
export function EnLigne({ texte }: { texte: string }) {
  const sortie: ReactNode[] = [];
  let fin = 0;
  for (const m of texte.matchAll(EN_LIGNE)) {
    const debut = m.index ?? 0;
    if (debut > fin) sortie.push(texte.slice(fin, debut));
    const brut = m[0];
    const cle = `${debut}`;
    if (m[1]) sortie.push(<code key={cle}>{brut.slice(1, -1)}</code>);
    else if (m[2]) sortie.push(<strong key={cle}><EnLigne texte={brut.slice(2, -2)} /></strong>);
    else if (m[3]) sortie.push(<em key={cle}><EnLigne texte={brut.slice(1, -1)} /></em>);
    else {
      const [, libelle, href] = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(brut) ?? [];
      sortie.push(lienSur(href ?? "")
        ? <a key={cle} href={href} rel="noopener noreferrer" target="_blank">{libelle}</a>
        : <span key={cle}>{libelle}</span>);
    }
    fin = debut + brut.length;
  }
  if (fin < texte.length) sortie.push(texte.slice(fin));
  return <>{sortie}</>;
}

/** Rapport Markdown rendu ; `niveauTitre` est le niveau HTML d'un titre « # ». */
export function Markdown({ texte, niveauTitre = 3 }: { texte: string; niveauTitre?: number }) {
  const blocs = analyserMarkdown(texte);
  return (
    <div className={styles.markdown}>
      {blocs.map((b, i) => {
        switch (b.type) {
          case "titre": {
            const niveau = Math.min(6, niveauTitre + b.niveau - 1);
            const Balise = `h${niveau}` as "h3";
            return <Balise key={i}><EnLigne texte={b.texte} /></Balise>;
          }
          case "paragraphe":
            return <p key={i}><EnLigne texte={b.texte} /></p>;
          case "liste": {
            const Balise = b.ordonnee ? "ol" : "ul";
            return <Balise key={i}>{b.elements.map((e, j) => <li key={j}><EnLigne texte={e} /></li>)}</Balise>;
          }
          case "tableau":
            return (
              <div key={i} className={styles.defilement}>
                <table className={styles.tableau}>
                  <thead>
                    <tr>{b.entetes.map((c, j) => (
                      <th key={j} scope="col" style={{ textAlign: b.alignements[j] }}><EnLigne texte={c} /></th>
                    ))}</tr>
                  </thead>
                  <tbody>
                    {b.lignes.map((l, j) => (
                      <tr key={j}>{b.entetes.map((_, k) => (
                        <td key={k} style={{ textAlign: b.alignements[k] }}><EnLigne texte={l[k] ?? ""} /></td>
                      ))}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case "code":
            return <pre key={i}><code>{b.texte}</code></pre>;
          case "citation":
            return <blockquote key={i}><EnLigne texte={b.texte} /></blockquote>;
          case "separateur":
            return <hr key={i} />;
        }
      })}
    </div>
  );
}
