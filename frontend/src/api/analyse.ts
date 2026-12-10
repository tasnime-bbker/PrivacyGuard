// Client de l'espace d'analyse (partie B) : routes `/api/analyse`, `/api/simulation`,
// `/api/fraude` et `/api/evaluations`. Même style que le client de A (`client.ts`),
// sans le modifier : `fetch`, conversion vérifiée de chaque réponse, erreurs typées.
import * as T from "./analyseTypes";
import { apiBaseForPage } from "../lib/api-base";

const apiBase = apiBaseForPage(process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api", "/api");
const cleSession = "privacyGuardSession";

/** Erreur d'appel : `code` du backend (forme `{error:{code,message}}`) ou code local. */
export class ErreurApi extends Error {
  constructor(public readonly code: string, message: string, public readonly statut: number) {
    super(message);
    this.name = "ErreurApi";
  }
}

const MESSAGES_PAR_DEFAUT: Record<string, string> = {
  RESEAU: "Le serveur ne répond pas. Vérifiez votre connexion, puis réessayez.",
  REQUETE_INVALIDE: "La demande n'a pas été acceptée. Vérifiez les informations saisies.",
  REPONSE_INVALIDE: "Le serveur a renvoyé une réponse inattendue.",
  SESSION_ABSENTE: "Aucune vérification en cours : lancez d'abord une vérification.",
};

function invalide(champ: string): ErreurApi {
  return new ErreurApi("REPONSE_INVALIDE", `${MESSAGES_PAR_DEFAUT.REPONSE_INVALIDE} (${champ})`, 200);
}

/** Session de collecte de A, gardée par son client dans `sessionStorage`. */
export function sessionCourante(): string {
  const session = typeof window === "undefined" ? null : window.sessionStorage.getItem(cleSession);
  if (!session) throw new ErreurApi("SESSION_ABSENTE", MESSAGES_PAR_DEFAUT.SESSION_ABSENTE, 0);
  return session;
}

async function requete(chemin: string, init?: RequestInit): Promise<unknown> {
  let reponse: Response;
  try {
    reponse = await fetch(`${apiBase}${chemin}`, {
      cache: "no-store",
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ErreurApi("RESEAU", MESSAGES_PAR_DEFAUT.RESEAU, 0);
  }
  const corps: unknown = await reponse.json().catch(() => null);
  if (!reponse.ok) {
    if (reponse.status === 422 && objetOuNull(corps)?.detail !== undefined) {
      throw new ErreurApi("REQUETE_INVALIDE", MESSAGES_PAR_DEFAUT.REQUETE_INVALIDE, 422);
    }
    const erreur = objetOuNull(objetOuNull(corps)?.error);
    const code = typeof erreur?.code === "string" ? erreur.code : `HTTP_${reponse.status}`;
    const message = typeof erreur?.message === "string"
      ? erreur.message
      : `Le serveur a rencontré une erreur (${reponse.status}). Réessayez dans un instant.`;
    throw new ErreurApi(code, message, reponse.status);
  }
  return corps;
}

// --- Lecture vérifiée -----------------------------------------------------------------
type Objet = Record<string, unknown>;

function objetOuNull(v: unknown): Objet | null {
  return typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Objet) : null;
}

function objet(v: unknown, champ: string): Objet {
  const o = objetOuNull(v);
  if (!o) throw invalide(champ);
  return o;
}

function texte(v: unknown, champ: string): string {
  if (typeof v !== "string") throw invalide(champ);
  return v;
}

function texteOuNull(v: unknown, champ: string): string | null {
  return v === null || v === undefined ? null : texte(v, champ);
}

function nombre(v: unknown, champ: string): number {
  if (typeof v !== "number" || !Number.isFinite(v)) throw invalide(champ);
  return v;
}

function nombreOuNull(v: unknown, champ: string): number | null {
  return v === null || v === undefined ? null : nombre(v, champ);
}

function booleen(v: unknown, champ: string): boolean {
  if (typeof v !== "boolean") throw invalide(champ);
  return v;
}

function liste<R>(v: unknown, champ: string, lire: (x: unknown) => R): R[] {
  if (!Array.isArray(v)) throw invalide(champ);
  return v.map(lire);
}

function unDe<L extends readonly string[]>(v: unknown, valeurs: L, champ: string): L[number] {
  if (typeof v !== "string" || !valeurs.includes(v)) throw invalide(champ);
  return v as L[number];
}

const textes = (v: unknown, champ: string) => liste(v, champ, (x) => texte(x, champ));
const codes = <L extends readonly string[]>(v: unknown, valeurs: L, champ: string) =>
  liste(v, champ, (x) => unDe(x, valeurs, champ));

// --- Conversions ----------------------------------------------------------------------
const ETATS = ["non_lancee", "en_cours", "terminee", "echouee"] as const;
const CLASSEMENTS = ["ok", "degrade", "partiel"] as const;

function lireBilan(v: unknown): T.Bilan {
  const o = objet(v, "bilan");
  return {
    captures: nombre(o.captures, "bilan"),
    vides: nombre(o.vides, "bilan"),
    ecarteesIdentite: nombre(o.ecartees_identite, "bilan"),
    sansDonneeUtilisateur: nombre(o.sans_donnee_utilisateur, "bilan"),
    bloquees: nombre(o.bloquees, "bilan"),
    classees: nombre(o.classees, "bilan"),
    replis: nombre(o.replis, "bilan"),
    nomSeul: nombre(o.nom_seul, "bilan"),
    ...(o.regles !== undefined ? { regles: nombre(o.regles, "bilan") } : {}),
  };
}

function lireEtat(v: unknown): T.EtatAnalyse {
  const o = objet(v, "état");
  const bilan = o.bilan === null || o.bilan === undefined ? null : lireBilan(o.bilan);
  return {
    etat: unDe(o.etat, ETATS, "état"),
    erreur: texteOuNull(o.erreur, "erreur"),
    classement: o.classement === null || o.classement === undefined ? null : unDe(o.classement, CLASSEMENTS, "classement"),
    trouvailles: nombre(o.trouvailles, "trouvailles"),
    faits: nombre(o.faits, "faits"),
    total: nombre(o.total, "total"),
    ...(bilan ? { bilan } : {}),
    ...(o.fournisseur_externe !== undefined && booleen(o.fournisseur_externe, "fournisseur externe")
      ? { fournisseurExterne: true as const } : {}),
  };
}

function lireTrouvaille(v: unknown): T.Trouvaille {
  const o = objet(v, "trouvaille");
  return {
    id: texte(o.id, "id"),
    domaine: texte(o.domaine, "domaine"),
    mode: unDe(o.mode, T.MODES, "mode"),
    categorie: unDe(o.categorie, T.CATEGORIES, "catégorie"),
    gravite: unDe(o.gravite, T.NIVEAUX, "gravité"),
    probabilite: nombre(o.probabilite, "probabilité"),
    statut: unDe(o.statut, T.STATUTS_TROUVAILLE, "statut"),
    extrait: texte(o.extrait, "extrait"),
    observeeLe: texte(o.observee_le, "date d'observation"),
    publieeLe: texteOuNull(o.publiee_le, "date de publication"),
    ...(o.nom_seul !== undefined && booleen(o.nom_seul, "nom seul") ? { nomSeul: true as const } : {}),
    ...(typeof o.agent === "string" && o.agent ? { agent: o.agent } : {}),
    ...(o.rubrique !== undefined && o.rubrique !== null ? { rubrique: unDe(o.rubrique, T.RUBRIQUES, "rubrique") } : {}),
    ...(typeof o.regle === "string" && o.regle ? { regle: o.regle } : {}),
    ...(o.homonyme_probable !== undefined && booleen(o.homonyme_probable, "homonyme probable")
      ? { homonymeProbable: true as const } : {}),
  };
}

function lireOrigines(v: unknown): T.Origines {
  const o = objet(v, "origines");
  const brutes = objet(o.origines, "origines");
  const origines: Record<string, T.OrigineTrouvaille> = {};
  for (const [id, valeur] of Object.entries(brutes)) {
    const x = objet(valeur, "origine");
    origines[id] = {
      texte: texte(x.texte, "texte d'origine"),
      url: texte(x.url, "url"),
      titre: typeof x.titre === "string" ? x.titre : "",
      identifiants: liste(x.identifiants, "identifiants", (i) => nombre(i, "identifiant")),
    };
  }
  return {
    origines,
    identifiants: liste(o.identifiants, "identifiants", (i) => {
      const x = objet(i, "identifiant");
      return { type: unDe(x.type, T.TYPES_IDENTIFIANT, "type"), valeur: texte(x.valeur, "valeur") };
    }),
    comptes: liste(o.comptes, "comptes", (c) => {
      const x = objet(c, "compte");
      const ou = (v: unknown) => (typeof v === "string" && v ? v : null);
      return { plateforme: ou(x.plateforme), url: ou(x.url), nom: ou(x.nom) };
    }),
    relations: o.relations === undefined ? [] : liste(o.relations, "relations", (r) => {
      const x = objet(r, "relation");
      return {
        plateforme: texte(x.plateforme, "plateforme"),
        contexte: unDe(x.contexte, T.CONTEXTES_RELATION, "contexte"),
        personne: texte(x.personne, "personne"),
      };
    }),
  };
}

function lireFiche(v: unknown): T.Fiche {
  const o = objet(v, "fiche");
  const graphe = objet(o.graphe, "graphe");
  return {
    jetons: textes(o.jetons, "jetons"),
    attributsSansJeton: codes(o.attributs_sans_jeton, T.ATTRIBUTS, "attributs sans jeton"),
    centresInteret: codes(o.centres_interet, T.INTERETS, "centres d'intérêt"),
    services: codes(o.services, T.SERVICES, "services"),
    relations: liste(o.relations, "relations", (x) => {
      const r = objet(x, "relation");
      return { type: unDe(r.type, T.TYPES_RELATION, "relation"), mentions: nombre(r.mentions, "mentions"),
        trouvailles: nombre(r.trouvailles, "trouvailles") };
    }),
    scenarios: liste(o.scenarios, "scénarios", (x) => {
      const s = objet(x, "scénario");
      return { code: unDe(s.code, T.SCENARIOS_ATTAQUE, "scénario"), types: codes(s.types, T.ATTRIBUTS, "types"),
        explication: texte(s.explication, "explication") };
    }),
    attributs: liste(o.attributs, "attributs", (x) => {
      const a = objet(x, "attribut");
      return {
        type: unDe(a.type, T.ATTRIBUTS, "type d'attribut"),
        centreInteret: a.centre_interet === null ? null : unDe(a.centre_interet, T.INTERETS, "centre d'intérêt"),
        service: a.service === null ? null : unDe(a.service, T.SERVICES, "service"),
        trouvailles: textes(a.trouvailles, "trouvailles"),
        domaines: textes(a.domaines, "domaines"),
        modes: codes(a.modes, T.MODES, "modes"),
        observeLe: texte(a.observe_le, "date"),
        confiance: nombre(a.confiance, "confiance"),
      };
    }),
    graphe: {
      noeuds: liste(graphe.noeuds, "nœuds", (x) => {
        const n = objet(x, "nœud");
        return { id: texte(n.id, "nœud"), type: texte(n.type, "type de nœud"), libelle: texte(n.libelle, "libellé") };
      }),
      aretes: liste(graphe.aretes, "arêtes", (x) => {
        const a = objet(x, "arête");
        return { source: texte(a.source, "source"), cible: texte(a.cible, "cible"), type: texte(a.type, "type d'arête") };
      }),
    },
    trouvaillesEcartees: nombre(o.trouvailles_ecartees, "trouvailles écartées"),
    construiteLe: texte(o.construite_le, "date de la fiche"),
  };
}

function lireAction(v: unknown): T.Action {
  const a = objet(v, "action");
  return {
    rang: nombre(a.rank, "rang"),
    code: unDe(a.code, T.CODES_ACTION, "action"),
    trouvailles: textes(a.finding_ids, "trouvailles"),
    effort: unDe(a.effort, T.EFFORTS, "effort"),
    gain: nombre(a.gain, "gain"),
  };
}

function lireEvaluation(v: unknown): T.Evaluation {
  const o = objet(v, "évaluation");
  const drapeaux = objet(o.flags, "indicateurs");
  return {
    evalueeLe: texte(o.assessed_at, "date"),
    statut: unDe(o.status, T.STATUTS_RISQUE, "statut"),
    score: nombre(o.global_score, "score"),
    niveau: unDe(o.level, T.NIVEAUX, "niveau"),
    scenarios: liste(o.scenarios, "scénarios", (x) => {
      const s = objet(x, "scénario");
      return { scenario: unDe(s.scenario, T.SCENARIOS_RISQUE, "scénario"), score: nombre(s.score, "score"),
        niveau: unDe(s.level, T.NIVEAUX, "niveau") };
    }),
    contributions: liste(o.contributions, "contributions", (x) => {
      const c = objet(x, "contribution");
      return {
        trouvaille: texte(c.finding_id, "trouvaille"),
        scenario: unDe(c.scenario, T.SCENARIOS_RISQUE, "scénario"),
        typeDonnee: unDe(c.data_type, T.TYPES_DONNEE, "type de donnée"),
        points: nombre(c.points, "points"),
        statutEr: unDe(c.er_status, T.STATUTS_ER, "statut d'identité"),
      };
    }),
    actions: liste(o.actions, "actions", lireAction),
    fraicheurInconnue: nombre(drapeaux.fraicheur_inconnue, "fraîcheur inconnue"),
    sansPersona: booleen(drapeaux.sans_persona, "sans fiche"),
    trouvaillesExclues: nombre(o.excluded_findings, "trouvailles exclues"),
  };
}

function lireRisque(v: unknown): T.Risque {
  const o = objet(v, "risque");
  return {
    evaluation: lireEvaluation(o.evaluation),
    historique: liste(o.historique, "historique", (x) => {
      const p = objet(x, "point");
      return { date: texte(p.date, "date"), score: nombre(p.score, "score"), niveau: unDe(p.niveau, T.NIVEAUX, "niveau") };
    }),
    actionsFaites: liste(o.actions_faites, "actions faites", lireAction),
  };
}

function lireIndice(v: unknown): T.IndiceMessage {
  const i = objet(v, "indice");
  return { code: unDe(i.code, T.INDICES, "indice"), champ: unDe(i.field, T.CHAMPS_INDICE, "champ"),
    debut: nombre(i.start, "début"), fin: nombre(i.end, "fin") };
}

function lireMessage(v: unknown): T.MessageSimulation {
  const m = objet(v, "message");
  return {
    id: texte(m.simulation_id, "simulation"),
    type: unDe(m.scenario_type, T.TYPES_SIMULATION, "type"),
    niveau: nombre(m.difficulty, "niveau"),
    lang: unDe(m.lang, T.LANGUES_SIMULATION, "langue"),
    expediteur: texte(m.sender_display, "expéditeur"),
    domaine: texte(m.sender_domain, "domaine"),
    objet: texte(m.subject, "objet"),
    corps: texte(m.body, "corps"),
    jetons: textes(m.tokens_used, "jetons"),
    bandeau: texte(objet(m.marker, "marqueur").banner, "bandeau"),
    indices: liste(m.clues, "indices", lireIndice),
    generation: unDe(m.generation, ["llm", "gabarit"] as const, "génération"),
    repli: texteOuNull(m.fallback_reason, "repli"),
  };
}

function lireRapport(v: unknown): T.Rapport {
  const r = objet(v, "rapport");
  return {
    id: texte(r.id, "id"),
    titre: texte(r.titre, "titre"),
    module: texte(r.module, "module"),
    date: texteOuNull(r.date, "date"),
    criteres: liste(r.criteres, "critères", (x) => {
      const c = objet(x, "critère");
      return {
        libelle: texte(c.libelle, "libellé"),
        valeur: nombreOuNull(c.valeur, "valeur"),
        comparaison: c.comparaison === null ? null : unDe(c.comparaison, [">=", "<=", "=="] as const, "comparaison"),
        objectif: nombreOuNull(c.objectif, "objectif"),
        unite: unDe(c.unite, ["%", "ratio", "nombre", "s", "booleen"] as const, "unité"),
        atteint: c.atteint === null ? null : booleen(c.atteint, "atteint"),
      };
    }),
  };
}

// --- Appels ---------------------------------------------------------------------------
const seg = encodeURIComponent;
const json = (corps: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(corps) });

export async function lancerAnalyse(session: string): Promise<T.EtatAnalyse> {
  return lireEtat(await requete(`/analyse/${seg(session)}`, { method: "POST" }));
}

export async function etatAnalyse(session: string): Promise<T.EtatAnalyse> {
  return lireEtat(await requete(`/analyse/${seg(session)}/etat`));
}

export async function trouvailles(session: string): Promise<T.Trouvaille[]> {
  const o = objet(await requete(`/analyse/${seg(session)}/trouvailles`), "réponse");
  return liste(o.trouvailles, "trouvailles", lireTrouvaille);
}

/** Texte d'origine, pour l'affichage au propriétaire seulement : jamais mis en cache ni gardé. */
export async function origines(session: string): Promise<T.Origines> {
  return lireOrigines(await requete(`/analyse/${seg(session)}/origines`));
}

export async function decider(session: string, trouvaille: string, decision: T.Decision): Promise<T.Trouvaille> {
  return lireTrouvaille(await requete(`/analyse/${seg(session)}/trouvailles/${seg(trouvaille)}/decision`,
    { method: "PUT", body: JSON.stringify({ decision }) }));
}

export async function fiche(session: string): Promise<T.Fiche> {
  return lireFiche(await requete(`/analyse/${seg(session)}/fiche`));
}

export async function risque(session: string): Promise<T.Risque> {
  return lireRisque(await requete(`/analyse/${seg(session)}/risque`));
}

/** Score si ces actions étaient faites ; rien n'est enregistré. */
export async function simuler(session: string, rangs: number[]): Promise<T.Evaluation> {
  return lireEvaluation(await requete(`/analyse/${seg(session)}/risque/simuler`, json({ rangs })));
}

export async function actionFaite(session: string, rang: number): Promise<T.Risque> {
  return lireRisque(await requete(`/analyse/${seg(session)}/actions/${rang}/fait`, { method: "POST" }));
}

export async function messageSimulation(session: string, lang: T.LangueSimulation,
  autorises: T.Attribut[]): Promise<T.ReponseMessage> {
  const o = objet(await requete(`/simulation/${seg(session)}/message`, json({ lang, autorises })), "réponse");
  return { mode: unDe(o.mode, ["apercu"] as const, "mode"), niveau: nombre(o.niveau, "niveau"),
    message: lireMessage(o.message) };
}

export async function resultatSimulation(session: string, simulation: string, issue: T.Issue,
  indices?: T.CaseCochee[]): Promise<T.ReponseResultat> {
  const corps = indices === undefined ? { issue } : { issue, indices };
  const o = objet(await requete(`/simulation/${seg(session)}/${seg(simulation)}/resultat`, json(corps)), "réponse");
  const d = objet(o.debrief, "débrief");
  return {
    niveau: nombre(o.niveau, "niveau"),
    debrief: {
      issue: unDe(d.outcome, T.ISSUES, "issue"),
      source: unDe(d.source, ["coches", "evenement"] as const, "source"),
      indices: liste(d.clues, "indices", (x) => ({
        ...lireIndice(x), etat: unDe(objet(x, "indice").state, T.ETATS_INDICE, "état de l'indice"),
      })),
      recommandations: codes(d.recommendations, T.RECOMMANDATIONS, "recommandations"),
    },
  };
}

export async function historiqueSimulation(session: string): Promise<T.HistoriqueSimulation> {
  const o = objet(await requete(`/simulation/${seg(session)}/historique`), "réponse");
  const acces = objet(o.acces, "accès");
  return {
    mode: unDe(o.mode, ["apercu"] as const, "mode"),
    niveau: nombre(o.niveau, "niveau"),
    acces: { autorise: booleen(acces.autorise, "accès"), code: texteOuNull(acces.code, "code d'accès") },
    resultats: liste(o.resultats, "résultats", (x) => {
      const r = objet(x, "résultat");
      return { id: texte(r.simulation_id, "simulation"), type: unDe(r.type, T.TYPES_SIMULATION, "type"),
        niveau: nombre(r.niveau, "niveau"), issue: unDe(r.issue, T.ISSUES, "issue"), date: texte(r.date, "date") };
    }),
  };
}

export async function analyserMessage(demande: T.DemandeVerification): Promise<T.Verdict> {
  const corps = demande.sessionId === undefined
    ? { texte: demande.texte, lang: demande.lang }
    : { texte: demande.texte, lang: demande.lang, session_id: demande.sessionId };
  const o = objet(await requete("/fraude/analyse", json(corps)), "verdict");
  return {
    score: nombre(o.score, "score"),
    niveau: unDe(o.level, T.NIVEAUX, "niveau"),
    signaux: liste(o.signals, "signaux", (x) => {
      const s = objet(x, "signal");
      return { nom: unDe(s.name, T.SIGNAUX_FRAUDE, "signal"), famille: unDe(s.family, ["linguistic", "technical"] as const, "famille"),
        points: nombre(s.points, "points"), explication: texte(s.explanation, "explication") };
    }),
    statutLinguistique: unDe(o.linguistic_status, ["ok", "unavailable", "refused"] as const, "analyse du texte"),
    statutTechnique: unDe(o.technical_status, ["ok", "partial", "unavailable"] as const, "inspection des liens"),
    exposition: liste(o.exposure, "exposition", (x) => {
      const e = objet(x, "source probable");
      return { trouvaille: texte(e.finding_id, "trouvaille"), categorie: unDe(e.category, T.CATEGORIES, "catégorie"),
        typeDonnee: texte(e.identifier_type, "type de donnée") };
    }),
    recommandations: codes(o.recommendations, T.RECOMMANDATIONS, "recommandations"),
    dejaClique: codes(o.already_clicked, T.RECOMMANDATIONS, "déjà cliqué"),
    dureeMs: nombre(o.duration_ms, "durée"),
  };
}

export async function evaluations(): Promise<T.Rapport[]> {
  return liste(objet(await requete("/evaluations"), "réponse").rapports, "rapports", lireRapport);
}

export async function texteEvaluation(id: string): Promise<T.TexteRapport> {
  const o = objet(await requete(`/evaluations/${seg(id)}`), "rapport");
  return { id: texte(o.id, "id"), titre: texte(o.titre, "titre"), texte: texte(o.texte, "texte") };
}

/** Statut du compte (A). L'e-mail renvoyé par A n'est pas gardé : les pages n'en ont pas besoin. */
export async function statutCompte(): Promise<T.StatutCompte> {
  const o = objet(await requete("/auth/status"), "statut du compte");
  return {
    authentification: booleen(o.enabled, "authentification"),
    connecte: o.signed_in === true,
    verifie: o.verified === true,
    ageVerifie: o.age_verified === true,
  };
}
