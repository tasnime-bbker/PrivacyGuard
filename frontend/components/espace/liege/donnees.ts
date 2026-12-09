// Tableau d'exposition : dossiers et fiches construits avec les vraies réponses.
// Aucune valeur en clair : domaines, extraits déjà masqués, codes traduits, nombres.
// Les tiers (« Relations visibles ») ne sont que comptés.
import {
  CATEGORIES, type Action, type AttributFiche, type Categorie, type Fiche, type Mode, type Niveau, type Risque,
  type Trouvaille,
} from "../../../src/api/analyseTypes";
import { nomSite, pluriel } from "../format";
import { libelle } from "../libelles";

/** Style du tampon : la forme du cadre change avec la gravité (pas seulement la couleur). */
export type StyleTampon = "high" | "medium" | "low" | "info";

export type Detail =
  | { type: "trouvaille"; trouvaille: Trouvaille; points: number; actions: Action[] }
  | { type: "attribut"; attribut: AttributFiche }
  | { type: "scenario"; scenario: Fiche["scenarios"][number] }
  | { type: "source"; domaine: string; modes: Mode[]; trouvailles: string[] };

export type CarteTableau = {
  id: string;
  titre: string;
  resume: string;
  tampon: { texte: string; style: StyleTampon } | null;
  aVerifier: boolean;
  gravite: Niveau | null;
  /** Texte en minuscules sur lequel porte la recherche. */
  recherche: string;
  detail: Detail;
};

export type Dossier = { cle: string; titre: string; couleur: string; cartes: CarteTableau[] };

export type Tableau = {
  dossiers: Dossier[];
  relations: { libelle: string; mentions: number; trouvailles: number }[];
  score: { score: number; niveau: Niveau } | null;
};

/** Couleurs d'onglet des dossiers, reprises de la palette de la maquette. */
const COULEURS: Record<Categorie | "fiche" | "scenarios" | "sources" | "relations", string> = {
  contact: "#c792ea",
  identity: "#7fd4ff",
  photo: "#f7dc6f",
  old_account: "#82e0aa",
  leaked_password: "#f1948a",
  other: "#8899aa",
  fiche: "#48c9b0",
  scenarios: "#ff6b6b",
  sources: "#a0b4c8",
  relations: "#ffd166",
};

const GRAVITE: Record<Niveau, { texte: string; style: StyleTampon }> = {
  critical: { texte: "critique", style: "high" },
  high: { texte: "élevée", style: "high" },
  medium: { texte: "moyenne", style: "medium" },
  low: { texte: "faible", style: "low" },
};

const EPINGLEES = new Set(["new", "to_review", "confirmed"]);

/** « E-mail », « Centre d'intérêt : Sport », « Service utilisé : Réseau social ». */
export function libelleAttribut(a: Pick<AttributFiche, "type" | "centreInteret" | "service">): string {
  const nom = libelle("attribut", a.type);
  if (a.centreInteret) return `${nom} : ${libelle("interet", a.centreInteret)}`;
  if (a.service) return `${nom} : ${libelle("service", a.service)}`;
  return nom;
}

const raccourcir = (texte: string, max = 110) => (texte.length > max ? `${texte.slice(0, max - 1).trimEnd()}…` : texte);
const minuscules = (...textes: string[]) => textes.join(" ").toLowerCase();

export function construireTableau({ trouvailles, fiche, risque }: {
  trouvailles: Trouvaille[]; fiche: Fiche | null; risque: Risque | null;
}): Tableau {
  const epinglees = trouvailles.filter((t) => EPINGLEES.has(t.statut));
  const evaluation = risque?.evaluation ?? null;
  const points = new Map<string, number>();
  for (const c of evaluation?.contributions ?? []) points.set(c.trouvaille, (points.get(c.trouvaille) ?? 0) + c.points);

  const dossiers: Dossier[] = [];

  for (const categorie of CATEGORIES) {
    const liste = epinglees.filter((t) => t.categorie === categorie);
    if (liste.length === 0) continue;
    const titre = libelle("categorie", categorie);
    dossiers.push({
      cle: `categorie-${categorie}`, titre, couleur: COULEURS[categorie],
      cartes: liste.map((t) => ({
        id: `trouvaille-${t.id}`,
        titre: nomSite(t.domaine),
        resume: raccourcir(t.extrait),
        tampon: GRAVITE[t.gravite],
        aVerifier: t.statut !== "confirmed",
        gravite: t.gravite,
        recherche: minuscules(nomSite(t.domaine), t.extrait, titre, libelle("mode", t.mode), GRAVITE[t.gravite].texte,
          libelle("statutTrouvaille", t.statut)),
        detail: {
          type: "trouvaille", trouvaille: t, points: Math.round(points.get(t.id) ?? 0),
          actions: (evaluation?.actions ?? []).filter((a) => a.trouvailles.includes(t.id)).sort((a, b) => a.rang - b.rang),
        },
      })),
    });
  }

  if (fiche && fiche.attributs.length > 0) {
    dossiers.push({
      cle: "fiche", titre: "Ce que la fiche en déduit", couleur: COULEURS.fiche,
      cartes: fiche.attributs.map((a, i) => {
        const titre = libelleAttribut(a);
        const resume = a.domaines.length ? `Trouvé sur ${a.domaines.map(nomSite).join(", ")}` : "Source non précisée";
        return {
          id: `attribut-${i}`, titre, resume,
          tampon: { texte: `sûr à ${Math.round(a.confiance * 100)} %`, style: "info" as const },
          aVerifier: false, gravite: null, recherche: minuscules(titre, resume), detail: { type: "attribut" as const, attribut: a },
        };
      }),
    });
  }

  if (fiche && fiche.scenarios.length > 0) {
    dossiers.push({
      cle: "scenarios", titre: "Scénarios d'attaque", couleur: COULEURS.scenarios,
      cartes: fiche.scenarios.map((s) => {
        const titre = libelle("scenarioAttaque", s.code);
        return {
          id: `scenario-${s.code}`, titre, resume: raccourcir(s.explication), tampon: null, aVerifier: false, gravite: null,
          recherche: minuscules(titre, s.explication, ...s.types.map((t) => libelle("attribut", t))),
          detail: { type: "scenario" as const, scenario: s },
        };
      }),
    });
  }

  const parDomaine = new Map<string, Trouvaille[]>();
  for (const t of epinglees) parDomaine.set(t.domaine, [...(parDomaine.get(t.domaine) ?? []), t]);
  if (parDomaine.size > 0) {
    dossiers.push({
      cle: "sources", titre: "Comment c'est trouvé", couleur: COULEURS.sources,
      cartes: [...parDomaine.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([domaine, liste]) => {
        const modes = [...new Set(liste.map((t) => t.mode))];
        const resume = `${pluriel(liste.length, "trouvaille")} · ${modes.map((m) => libelle("mode", m)).join(", ")}`;
        return {
          id: `source-${domaine}`, titre: nomSite(domaine), resume, tampon: null, aVerifier: false, gravite: null,
          recherche: minuscules(nomSite(domaine), resume),
          detail: { type: "source" as const, domaine, modes, trouvailles: liste.map((t) => `trouvaille-${t.id}`) },
        };
      }),
    });
  }

  return {
    dossiers,
    relations: (fiche?.relations ?? []).map((r) => ({
      libelle: libelle("relation", r.type), mentions: r.mentions, trouvailles: r.trouvailles,
    })),
    score: evaluation ? { score: evaluation.score, niveau: evaluation.niveau } : null,
  };
}

export const COULEUR_RELATIONS = COULEURS.relations;
