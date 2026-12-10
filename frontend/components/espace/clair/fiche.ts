// Fiche « ce qu'un escroc sait de vous » en clair : valeurs réelles, dédoublonnées,
// groupées par type, chacune avec ses sources. Construite en mémoire, dans le navigateur,
// pour le propriétaire seulement : elle n'est ni gardée ni envoyée.
import type {
  AttributFiche, ContexteRelation, Origines, Relation, Rubrique, Service, Trouvaille, TypeIdentifiant,
} from "../../../src/api/analyseTypes";
import { nomSite, nomSource } from "../format";
import { aplatir, surfacesTiers } from "./alignement";

export type EntreeFiche = {
  valeur: string;
  sources: string[];
  /** Aucune des trouvailles qui la portent n'est encore confirmée. */
  aConfirmer: boolean;
  /** Nombre de trouvailles distinctes où la valeur apparaît. */
  trouvailles: number;
};
export type GroupeFiche = { cle: string; titre: string; entrees: EntreeFiche[] };

const GROUPES: [string, string][] = [
  ["nom", "Nom"], ["email", "E-mails"], ["telephone", "Téléphones"], ["pseudo", "Pseudos"],
  ["comptes", "Comptes en ligne"], ["lieux", "Lieux"], ["etudes_travail", "Études et travail"],
  ["agenda", "Événements"], ["photos", "Photos"],
];
const GROUPE_IDENTIFIANT: Record<TypeIdentifiant, string> = {
  name: "nom", email: "email", phone: "telephone", handle: "pseudo",
  city: "lieux", employer: "etudes_travail", school: "etudes_travail",
};
const RUBRIQUES_TEXTE: Rubrique[] = ["lieux", "etudes_travail", "agenda", "photos"];
const SEUIL_PROBABLE = 0.5;
const LONGUEUR_TEXTE = 160;

export { nomSource } from "../format";

/** Trouvailles retenues : confirmées, ou probables (≥ 0,5) à confirmer ; jamais un homonyme probable. */
export function retenue(t: Trouvaille): boolean {
  if (t.homonymeProbable || t.statut === "rejected" || t.statut === "removed" || t.statut === "archived") return false;
  return t.statut === "confirmed" || t.probabilite >= SEUIL_PROBABLE;
}

export function adresseCourte(url: string): string {
  return url.replace(/^https?:\/\//i, "").replace(/^www\./i, "").replace(/\/+$/, "");
}

const TIERS = "[autre personne]";
const JETON = /<(USER|OTHER)_([A-Z]+)(?:_\d+)?>/g;

/**
 * Texte d'origine sans aucun nom de tiers : chaque nom caché sous un jeton `<OTHER_…>`
 * devient « [autre personne] ». Si l'alignement échoue, l'extrait masqué sert de base
 * (jetons tiers remplacés de même) : un nom de tiers n'apparaît jamais dans la fiche.
 */
export function sansTiers(extrait: string, texte: string): string {
  const surfaces = surfacesTiers(extrait, texte);
  if (surfaces === null) {
    return aplatir(extrait.replace(JETON, (_, qui: string) => (qui === "OTHER" ? TIERS : "[vous]")));
  }
  let sortie = aplatir(texte);
  for (const s of [...surfaces].sort((a, b) => b.length - a.length)) sortie = sortie.split(s).join(TIERS);
  return sortie;
}

function court(texte: string): string {
  const plat = aplatir(texte);
  return plat.length > LONGUEUR_TEXTE ? `${plat.slice(0, LONGUEUR_TEXTE).trimEnd()}…` : plat;
}

export function construireFicheClaire(trouvailles: Trouvaille[], o: Origines): GroupeFiche[] {
  const groupes = new Map<string, Map<string, EntreeFiche>>(GROUPES.map(([cle]) => [cle, new Map()]));

  const vues = new Map<string, Set<string>>();

  function ajouter(groupe: string, valeur: string, source: string, aConfirmer: boolean, cle = valeur.toLowerCase(),
    trouvaille?: string) {
    const entrees = groupes.get(groupe);
    if (!entrees || !valeur) return;
    const ids = vues.get(`${groupe}|${cle}`) ?? new Set<string>();
    if (trouvaille) ids.add(trouvaille);
    vues.set(`${groupe}|${cle}`, ids);
    const deja = entrees.get(cle);
    if (!deja) {
      entrees.set(cle, { valeur, sources: [source], aConfirmer, trouvailles: ids.size });
      return;
    }
    if (!deja.sources.includes(source)) deja.sources.push(source);
    deja.aConfirmer = deja.aConfirmer && aConfirmer;
    deja.trouvailles = ids.size;
  }

  function plateformeDuPseudo(pseudo: string, t: Trouvaille): string | null {
    const compte = o.comptes.find((c) => c.url?.toLowerCase().includes(pseudo.toLowerCase()));
    if (compte?.plateforme) return compte.plateforme;
    return t.agent && !t.agent.startsWith("IDCrawl") && t.agent !== "Recherche web" ? t.agent : null;
  }

  for (const c of o.comptes) {
    if (!c.url) continue;
    const adresse = adresseCourte(c.url);
    ajouter("comptes", c.plateforme ? `${c.plateforme} : ${adresse}` : adresse, "Profil sélectionné", false,
      adresse.toLowerCase());
  }

  for (const t of trouvailles) {
    const origine = o.origines[t.id];
    if (!origine || !retenue(t)) continue;
    const source = nomSource(t);
    const aConfirmer = t.statut !== "confirmed";
    for (const indice of origine.identifiants) {
      const ident = o.identifiants[indice];
      if (!ident) continue;
      const groupe = GROUPE_IDENTIFIANT[ident.type];
      const plateforme = ident.type === "handle" ? plateformeDuPseudo(ident.valeur, t) : null;
      ajouter(groupe, plateforme ? `${ident.valeur} (${plateforme})` : ident.valeur, source, aConfirmer,
        ident.valeur.toLowerCase(), t.id);
    }
    if (t.rubrique === "comptes") {
      const adresse = adresseCourte(origine.url);
      const qui = t.agent && !t.agent.startsWith("IDCrawl") && t.agent !== "Recherche web" ? t.agent : nomSource(t);
      ajouter("comptes", `${qui} : ${adresse}`, source, aConfirmer, adresse.toLowerCase(), t.id);
    } else if (t.rubrique && RUBRIQUES_TEXTE.includes(t.rubrique)) {
      const texte = court(sansTiers(t.extrait, origine.texte));
      ajouter(t.rubrique, texte, source, aConfirmer, texte.toLowerCase(), t.id);
    }
  }

  return GROUPES
    .map(([cle, titre]) => ({ cle, titre, entrees: [...(groupes.get(cle)?.values() ?? [])] }))
    .filter((g) => g.entrees.length > 0);
}

// --- Services utilisés, avec leur origine ------------------------------------------
export type ServiceFiche = { service: Service; sources: string[] };

/** Chaque service de la fiche, avec les sources (plateformes) qui l'ont révélé. */
export function servicesAvecOrigine(attributs: AttributFiche[], trouvailles: Trouvaille[]): ServiceFiche[] {
  const parId = new Map(trouvailles.map((t) => [t.id, t]));
  const services = new Map<Service, Set<string>>();
  for (const a of attributs) {
    if (a.type !== "service_utilise" || !a.service) continue;
    const sources = services.get(a.service) ?? new Set<string>();
    const parTrouvaille = a.trouvailles.map((id) => parId.get(id)).filter((t): t is Trouvaille => !!t).map(nomSource);
    for (const s of parTrouvaille.length ? parTrouvaille : a.domaines.map(nomSite)) sources.add(s);
    services.set(a.service, sources);
  }
  return [...services.entries()].map(([service, sources]) => ({ service, sources: [...sources] }));
}

// --- Relations visibles : des tiers COMPTÉS, jamais nommés --------------------------
export type GroupeRelations = { plateforme: string; contexte: ContexteRelation; personnes: number; apparitions: number };
export type StatsRelations = {
  personnes: number;
  /** Personnes qui reviennent au moins deux fois. */
  recurrentes: number;
  /** Apparitions de la personne la plus fréquente. */
  maxApparitions: number;
  groupes: GroupeRelations[];
};

/** Comptes calculés sur des clés opaques : aucun nom n'entre ni ne sort. */
export function statsRelations(relations: Relation[]): StatsRelations {
  const parPersonne = new Map<string, number>();
  const parGroupe = new Map<string, { plateforme: string; contexte: ContexteRelation; cles: Set<string>; n: number }>();
  for (const r of relations) {
    parPersonne.set(r.personne, (parPersonne.get(r.personne) ?? 0) + 1);
    const cle = `${r.plateforme}|${r.contexte}`;
    const g = parGroupe.get(cle) ?? { plateforme: r.plateforme, contexte: r.contexte, cles: new Set<string>(), n: 0 };
    g.cles.add(r.personne);
    g.n += 1;
    parGroupe.set(cle, g);
  }
  const frequences = [...parPersonne.values()];
  return {
    personnes: parPersonne.size,
    recurrentes: frequences.filter((n) => n >= 2).length,
    maxApparitions: frequences.length ? Math.max(...frequences) : 0,
    groupes: [...parGroupe.values()]
      .map((g) => ({ plateforme: g.plateforme, contexte: g.contexte, personnes: g.cles.size, apparitions: g.n }))
      .sort((a, b) => b.personnes - a.personnes || a.plateforme.localeCompare(b.plateforme)),
  };
}
