// Données FICTIVES pour les tests des pages : domaines en `.test`, jetons de masquage,
// aucune valeur personnelle. Elles ont déjà la forme rendue par le client (`analyse.ts`).
import type * as T from "../../../src/api/analyseTypes";

export const SESSION = "session-test";

export function trouvaille(id: string, autres: Partial<T.Trouvaille> = {}): T.Trouvaille {
  return {
    id,
    domaine: "profils.test",
    mode: "public_page",
    categorie: "contact",
    gravite: "medium",
    probabilite: 0.92,
    statut: "confirmed",
    extrait: "Profil de <USER_PERSON>, courriel <USER_EMAIL>",
    observeeLe: "2026-11-02T10:00:00+00:00",
    publieeLe: null,
    ...autres,
  };
}

export const TROUVAILLES: T.Trouvaille[] = [
  trouvaille("t-1"),
  trouvaille("t-2", { domaine: "base-fuites.test", mode: "breach_api", categorie: "leaked_password", gravite: "critical",
    probabilite: 0.97, extrait: "<USER_EMAIL> présent dans une fuite" }),
  trouvaille("t-3", { domaine: "forum.test", categorie: "old_account", statut: "to_review", probabilite: 0.41,
    extrait: "Ancien compte <USER_HANDLE>" }),
];

export const ETAT_TERMINE: T.EtatAnalyse = {
  etat: "terminee", erreur: null, classement: "ok", trouvailles: 3, faits: 3, total: 3,
};

export function action(rang: number, autres: Partial<T.Action> = {}): T.Action {
  return { rang, code: "changer_mot_de_passe", trouvailles: ["t-2"], effort: "faible", gain: 12, ...autres };
}

export function evaluation(autres: Partial<T.Evaluation> = {}): T.Evaluation {
  return {
    evalueeLe: "2026-12-01T09:00:00+00:00",
    statut: "ok",
    score: 58,
    niveau: "high",
    scenarios: [
      { scenario: "phishing_cible", score: 58, niveau: "high" },
      { scenario: "fraude_financiere", score: 41, niveau: "high" },
      { scenario: "reputation", score: 14, niveau: "low" },
    ],
    contributions: [
      { trouvaille: "t-2", scenario: "phishing_cible", typeDonnee: "mot_de_passe", points: 30, statutEr: "confirmed" },
      { trouvaille: "t-2", scenario: "fraude_financiere", typeDonnee: "mot_de_passe", points: 10, statutEr: "confirmed" },
      { trouvaille: "t-1", scenario: "phishing_cible", typeDonnee: "coordonnee", points: 20, statutEr: "confirmed" },
    ],
    actions: [
      action(1),
      action(2, { code: "demander_dereferencement", trouvailles: ["t-1"], effort: "moyen", gain: 5 }),
    ],
    fraicheurInconnue: 0,
    sansPersona: false,
    trouvaillesExclues: 0,
    ...autres,
  };
}

export function risque(autres: Partial<T.Risque> = {}): T.Risque {
  return {
    evaluation: evaluation(),
    historique: [
      { date: "2026-11-01T09:00:00+00:00", score: 66, niveau: "high" },
      { date: "2026-12-01T09:00:00+00:00", score: 58, niveau: "high" },
    ],
    actionsFaites: [],
    ...autres,
  };
}

export const FICHE: T.Fiche = {
  jetons: ["<USER_PERSON>", "<USER_EMAIL>"],
  attributsSansJeton: ["ville", "employeur"],
  centresInteret: ["sport", "cuisine"],
  services: ["reseau_social", "commerce_en_ligne"],
  relations: [{ type: "PERSON", mentions: 3, trouvailles: 2 }],
  scenarios: [
    { code: "hameconnage_cible", types: ["email", "employeur"],
      explication: "Un message piégé peut citer votre employeur." },
    { code: "usurpation_identite", types: ["nom"], explication: "Un faux profil peut reprendre votre nom." },
  ],
  attributs: [],
  graphe: {
    noeuds: [
      { id: "utilisateur", type: "utilisateur", libelle: "utilisateur" },
      { id: "source-1", type: "source", libelle: "profils.test" },
      { id: "attribut-1", type: "attribut", libelle: "email" },
      { id: "attribut-2", type: "attribut", libelle: "centre_interet:sport" },
      { id: "relation-PERSON", type: "relation", libelle: "PERSON" },
    ],
    aretes: [
      { source: "utilisateur", cible: "attribut-1", type: "expose" },
      { source: "utilisateur", cible: "attribut-2", type: "expose" },
      { source: "attribut-1", cible: "source-1", type: "trouve_sur" },
      { source: "utilisateur", cible: "relation-PERSON", type: "relation" },
    ],
  },
  trouvaillesEcartees: 2,
  construiteLe: "2026-12-01T09:00:00+00:00",
};

export const MESSAGE: T.MessageSimulation = {
  id: "sim-1",
  type: "colis",
  niveau: 2,
  lang: "fr",
  expediteur: "Livraisons Exemple",
  domaine: "suivi-colis.test",
  objet: "Votre colis vous attend",
  corps: "Bonjour <USER_PERSON>, réglez les frais avant demain : {lien_entrainement}",
  jetons: ["<USER_PERSON>"],
  bandeau: "[SIMULATION] Ceci est un exercice d'entraînement.",
  indices: [{ code: "urgence", champ: "body", debut: 40, fin: 52 }],
  generation: "gabarit",
  repli: null,
};

export function historiqueSimulation(autres: Partial<T.HistoriqueSimulation> = {}): T.HistoriqueSimulation {
  return {
    mode: "apercu",
    niveau: 2,
    acces: { autorise: true, code: null },
    resultats: [
      { id: "sim-0", type: "banque_fictive", niveau: 1, issue: "signale", date: "2026-11-20T09:00:00+00:00" },
      { id: "sim-00", type: "colis", niveau: 2, issue: "clique", date: "2026-11-27T09:00:00+00:00" },
    ],
    ...autres,
  };
}

export const VERDICT: T.Verdict = {
  score: 70,
  niveau: "high",
  signaux: [
    { nom: "urgence", famille: "linguistic", points: 20, explication: "Le message vous presse." },
    { nom: "url_non_chiffree", famille: "technical", points: 10, explication: "Le lien n'est pas chiffré." },
  ],
  statutLinguistique: "ok",
  statutTechnique: "ok",
  exposition: [{ trouvaille: "t-1", categorie: "contact", typeDonnee: "email" }],
  recommandations: ["ne_pas_cliquer", "verifier_par_canal_officiel"],
  dejaClique: ["changer_mot_de_passe", "contacter_banque"],
  dureeMs: 120,
};

export const RAPPORTS: T.Rapport[] = [
  {
    id: "risque", titre: "Score de risque", module: "risque", date: "2026-11-30",
    criteres: [
      { libelle: "Paires de cas cohérentes", valeur: 7, comparaison: ">=", objectif: 8, unite: "nombre", atteint: false },
      { libelle: "Cas calculés à la main", valeur: 100, comparaison: "==", objectif: 100, unite: "%", atteint: true },
    ],
  },
  {
    id: "fraude", titre: "Analyse de fraude", module: "fraude", date: null,
    criteres: [{ libelle: "Précision", valeur: null, comparaison: ">=", objectif: 0.9, unite: "ratio", atteint: null }],
  },
];
