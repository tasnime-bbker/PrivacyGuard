// Alignement extrait masqué ↔ texte d'origine, pour retrouver les noms de tiers.
// Il ne sert qu'au style discret « autre personne » : en cas d'échec, le texte d'origine
// est montré sans ce style. Rien n'est envoyé ni gardé.

const JETON = /<(USER|OTHER)_[A-Z]+(?:_\d+)?>/g;
const LONGUEUR_MAX = 2000;

/** Texte sur une ligne, comme l'extrait du serveur (espaces regroupés). */
export function aplatir(texte: string): string {
  return texte.split(/\s+/).filter(Boolean).join(" ");
}

function echapper(litteral: string): string {
  return litteral.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function motifLitteral(litteral: string): string {
  return litteral.split(/\s+/).map(echapper).join("\\s+");
}

/**
 * Textes d'origine cachés derrière les jetons de tiers (`<OTHER_…>`), dans l'ordre et
 * sans doublon ; liste vide s'il n'y en a pas ; null si l'alignement échoue.
 */
export function surfacesTiers(extrait: string, origine: string): string[] | null {
  const coupe = extrait.endsWith("…");
  const masque = coupe ? extrait.slice(0, -1) : extrait;
  const jetons = [...masque.matchAll(JETON)];
  if (!jetons.some((j) => j[1] === "OTHER")) return [];
  const texte = aplatir(origine).slice(0, LONGUEUR_MAX);

  let motif = "^";
  let fin = 0;
  for (const j of jetons) {
    const debut = j.index ?? 0;
    motif += motifLitteral(masque.slice(fin, debut)) + "(.+?)";
    fin = debut + j[0].length;
  }
  const reste = masque.slice(fin);
  motif += motifLitteral(reste) + (coupe ? "" : "\\s*$");

  let trouve: RegExpExecArray | null;
  try {
    trouve = new RegExp(motif, "u").exec(texte);
  } catch {
    return null;
  }
  if (!trouve) return null;
  // Un jeton tout en fin d'extrait coupé n'a pas de borne fiable : on ne le retient pas.
  const dernierSansBorne = coupe && reste.trim() === "";
  const surfaces: string[] = [];
  jetons.forEach((j, i) => {
    if (j[1] !== "OTHER" || (dernierSansBorne && i === jetons.length - 1)) return;
    const surface = (trouve?.[i + 1] ?? "").trim();
    if (surface && !surfaces.includes(surface)) surfaces.push(surface);
  });
  return surfaces;
}
