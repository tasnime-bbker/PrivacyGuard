import styles from "./espace.module.css";

// Format des jetons du masquage : <USER_T>, <USER_T_n>, <OTHER_T_n>.
const JETON = /<(USER|OTHER)_([A-Z]+)(?:_\d+)?>/g;

const DONNEE: Record<string, [string, string]> = {
  PERSON: ["Votre nom", "Nom d'une autre personne"],
  EMAIL: ["Votre e-mail", "E-mail d'une autre personne"],
  PHONE: ["Votre téléphone", "Téléphone d'une autre personne"],
  HANDLE: ["Votre pseudo", "Pseudo d'une autre personne"],
  IBAN: ["Votre compte bancaire", "Compte bancaire d'une autre personne"],
  ADDRESS: ["Votre adresse", "Adresse d'une autre personne"],
};

function description(jeton: string): string {
  const [, qui, type] = /<(USER|OTHER)_([A-Z]+)/.exec(jeton) ?? [];
  const textes = DONNEE[type ?? ""];
  if (!textes) return "Donnée masquée";
  return `${qui === "USER" ? textes[0] : textes[1]} (masqué)`;
}

/** Un jeton de masquage, en police à chasse fixe, expliqué au survol et aux lecteurs d'écran. */
export function Jeton({ valeur }: { valeur: string }) {
  return <span className={styles.jeton} title={description(valeur)} data-jeton="">{valeur}</span>;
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
