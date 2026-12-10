// Découpe d'un texte d'origine : identifiants de l'utilisateur (marque « moi ») et noms
// de tiers (marque « tiers »). La casse est ignorée ; un mot n'est jamais marqué à
// l'intérieur d'un autre mot.
import type { IdentifiantSession, TypeIdentifiant } from "../../../src/api/analyseTypes";

export type Morceau = { texte: string; marque?: "moi" | "tiers"; type?: TypeIdentifiant };

type Repere = { debut: number; fin: number; marque: "moi" | "tiers"; type?: TypeIdentifiant };

const LETTRE = "[\\p{L}\\p{N}_]";
const MOT_DU_NOM_MIN = 3;

function echapper(litteral: string): string {
  return litteral.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function reperes(texte: string, valeur: string, marque: Repere["marque"], type?: TypeIdentifiant): Repere[] {
  const v = valeur.trim();
  if (!v) return [];
  const motif = new RegExp(`(?<!${LETTRE})${echapper(v).replace(/\s+/g, "\\s+")}(?!${LETTRE})`, "giu");
  return [...texte.matchAll(motif)].map((m) => ({
    debut: m.index ?? 0, fin: (m.index ?? 0) + m[0].length, marque, ...(type ? { type } : {}),
  }));
}

export function decouper(texte: string, identifiants: IdentifiantSession[], tiers: string[]): Morceau[] {
  const tous: Repere[] = [];
  for (const i of identifiants) {
    tous.push(...reperes(texte, i.valeur, "moi", i.type));
    if (i.type === "name") {
      for (const mot of i.valeur.split(/\s+/)) {
        if (mot.length >= MOT_DU_NOM_MIN) tous.push(...reperes(texte, mot, "moi", "name"));
      }
    }
  }
  for (const t of tiers) tous.push(...reperes(texte, t, "tiers"));

  // Le plus tôt, puis le plus long ; sans chevauchement.
  tous.sort((a, b) => a.debut - b.debut || (b.fin - b.debut) - (a.fin - a.debut));
  const morceaux: Morceau[] = [];
  let curseur = 0;
  for (const r of tous) {
    if (r.debut < curseur) continue;
    if (r.debut > curseur) morceaux.push({ texte: texte.slice(curseur, r.debut) });
    morceaux.push({ texte: texte.slice(r.debut, r.fin), marque: r.marque, ...(r.type ? { type: r.type } : {}) });
    curseur = r.fin;
  }
  if (curseur < texte.length) morceaux.push({ texte: texte.slice(curseur) });
  return morceaux;
}
