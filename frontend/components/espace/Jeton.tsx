import styles from "./espace.module.css";

// Format des jetons du masquage : <USER_T>, <USER_T_n>, <OTHER_T_n>. Le jeton ne contient
// jamais la valeur : on affiche seulement ce qu'il cache (« Votre e-mail (masqué) »).
const JETON = /<(USER|OTHER)_([A-Z]+)(?:_\d+)?>/g;

const DONNEE: Record<string, [string, string]> = {
  PERSON: ["Votre nom", "Nom d'une autre personne"],
  EMAIL: ["Votre e-mail", "E-mail d'une autre personne"],
  PHONE: ["Votre téléphone", "Téléphone d'une autre personne"],
  HANDLE: ["Votre pseudo", "Pseudo d'une autre personne"],
  IBAN: ["Votre compte bancaire", "Compte bancaire d'une autre personne"],
  ADDRESS: ["Votre adresse", "Adresse d'une autre personne"],
};

/** Texte lisible d'un jeton ; les tiers sont numérotés pour être distingués. */
export function description(jeton: string): string {
  const [, qui, type, rang] = /<(USER|OTHER)_([A-Z]+)(?:_(\d+))?>/.exec(jeton) ?? [];
  const textes = DONNEE[type ?? ""];
  if (!textes) return "Donnée masquée";
  if (qui === "USER") return `${textes[0]} (masqué)`;
  return `${textes[1]}${rang ? ` n°${rang}` : ""} (masqué)`;
}

/** Un jeton de masquage, affiché comme une pastille lisible. Le jeton reste en attribut. */
export function Jeton({ valeur }: { valeur: string }) {
  return <span className={styles.jeton} data-jeton={valeur}>{description(valeur)}</span>;
}

/** Extrait masqué : le texte tel quel, chaque jeton rendu par `Jeton`. */
export function TexteMasque({ texte }: { texte: string }) {
  const morceaux: (string | { jeton: string })[] = [];
  let fin = 0;
  for (const trouve of texte.matchAll(JETON)) {
    const debut = trouve.index ?? 0;
    if (debut > fin) morceaux.push(texte.slice(fin, debut));
    morceaux.push({ jeton: trouve[0] });
    fin = debut + trouve[0].length;
  }
  if (fin < texte.length) morceaux.push(texte.slice(fin));
  return <>{morceaux.map((m, i) => typeof m === "string" ? m : <Jeton key={i} valeur={m.jeton} />)}</>;
}
