// Types de l'espace d'analyse (partie B), en français et en camelCase.
// Les vocabulaires reprennent EXACTEMENT les codes des contrats du backend
// (`backend/app/contracts_models`). Aucune valeur en clair : jetons, codes et nombres.

export const NIVEAUX = ["low", "medium", "high", "critical"] as const;
export const CATEGORIES = ["contact", "identity", "photo", "old_account", "leaked_password", "other"] as const;
export const STATUTS_TROUVAILLE = ["new", "to_review", "confirmed", "rejected", "archived", "removed"] as const;
export const MODES = ["search_api", "public_page", "export_import", "oauth", "breach_api"] as const;
export const SCENARIOS_RISQUE = ["usurpation", "phishing_cible", "harcelement", "reputation", "fraude_financiere"] as const;
export const STATUTS_RISQUE = ["ok", "partiel", "vide"] as const;
export const EFFORTS = ["faible", "moyen", "eleve"] as const;
export const CODES_ACTION = ["changer_mot_de_passe", "demander_dereferencement", "supprimer_compte", "demander_effacement"] as const;
export const TYPES_DONNEE = [
  "mot_de_passe", "identite", "photo", "coordonnee", "ancien_compte", "autre", "nom", "email", "telephone", "pseudo",
  "ville", "employeur", "etablissement", "centre_interet", "service_utilise",
] as const;
export const STATUTS_ER = ["confirmed", "to_review"] as const;
export const ATTRIBUTS = [
  "nom", "email", "telephone", "pseudo", "ville", "employeur", "etablissement", "centre_interet", "service_utilise",
] as const;
export const INTERETS = [
  "sport", "musique", "cinema_series", "lecture", "jeux_video", "voyage", "cuisine", "technologie", "photographie",
  "art", "mode", "nature", "automobile", "bricolage", "animaux",
] as const;
export const SERVICES = [
  "reseau_social", "reseau_professionnel", "messagerie", "depot_code", "forum_technique", "commerce_en_ligne",
  "streaming", "jeu_en_ligne", "annuaire", "emploi", "blog", "partage_photo", "formation_en_ligne",
] as const;
export const SCENARIOS_ATTAQUE = ["usurpation_identite", "hameconnage_cible", "reinitialisation_compte", "harcelement"] as const;
export const TYPES_RELATION = ["PERSON", "EMAIL", "PHONE", "HANDLE", "IBAN", "ADDRESS"] as const;
export const SIGNAUX_FRAUDE = [
  "urgence", "autorite", "demande_identifiants", "demande_paiement", "usurpation", "promesse_irrealiste",
  "secret_ou_isolement", "identifiants_dans_url", "ressemble_marque_connue", "hote_mixte_ou_idn", "hote_invalide",
  "reply_to_different", "authentification_declaree_en_echec", "url_non_chiffree",
] as const;
export const RECOMMANDATIONS = [
  "ne_pas_cliquer", "ne_pas_repondre", "verifier_par_canal_officiel", "signaler_message", "supprimer_message",
  "changer_mot_de_passe", "activer_double_authentification", "deconnecter_sessions", "contacter_banque",
  "analyser_appareil", "surveiller_comptes",
] as const;
export const INDICES = [
  "urgence", "autorite", "demande_identifiants", "demande_paiement", "promesse_irrealiste", "secret_ou_isolement",
  "salutation_generique", "domaine_incoherent", "expediteur_inattendu", "faute_langue", "menace_sanction",
  "piece_jointe_inattendue", "code_qr_inattendu", "personnalisation_trompeuse",
] as const;
export const CHAMPS_INDICE = ["subject", "body", "sender_display", "sender_domain"] as const;
export const ETATS_INDICE = ["repere", "manque", "non_evalue"] as const;
export const ISSUES = ["signale", "clique", "ignore"] as const;
export const TYPES_SIMULATION = [
  "colis", "banque_fictive", "support_technique", "offre_emploi", "reseau_social", "remboursement", "fausse_facture", "code_qr",
] as const;
export const LANGUES_SIMULATION = ["fr", "en"] as const;
export const LANGUES_MESSAGE = ["fr", "en", "ar"] as const;
/** Rubriques de l'espace : elles complètent les six catégories du contrat sans les changer. */
export const RUBRIQUES = [
  "comptes", "ancien_compte", "coordonnees", "lieux", "etudes_travail", "agenda", "photos", "proches", "fuites", "identite", "autre",
] as const;
export const TYPES_IDENTIFIANT = ["name", "email", "phone", "handle", "city", "employer", "school"] as const;

export type Niveau = (typeof NIVEAUX)[number];
export type Categorie = (typeof CATEGORIES)[number];
export type StatutTrouvaille = (typeof STATUTS_TROUVAILLE)[number];
export type Mode = (typeof MODES)[number];
export type ScenarioRisque = (typeof SCENARIOS_RISQUE)[number];
export type StatutRisque = (typeof STATUTS_RISQUE)[number];
export type Effort = (typeof EFFORTS)[number];
export type CodeAction = (typeof CODES_ACTION)[number];
export type TypeDonnee = (typeof TYPES_DONNEE)[number];
export type StatutEr = (typeof STATUTS_ER)[number];
export type Attribut = (typeof ATTRIBUTS)[number];
export type Interet = (typeof INTERETS)[number];
export type Service = (typeof SERVICES)[number];
export type ScenarioAttaque = (typeof SCENARIOS_ATTAQUE)[number];
export type TypeRelation = (typeof TYPES_RELATION)[number];
export type SignalFraude = (typeof SIGNAUX_FRAUDE)[number];
export type Recommandation = (typeof RECOMMANDATIONS)[number];
export type Indice = (typeof INDICES)[number];
export type ChampIndice = (typeof CHAMPS_INDICE)[number];
export type EtatIndice = (typeof ETATS_INDICE)[number];
export type Issue = (typeof ISSUES)[number];
export type TypeSimulation = (typeof TYPES_SIMULATION)[number];
export type LangueSimulation = (typeof LANGUES_SIMULATION)[number];
export type LangueMessage = (typeof LANGUES_MESSAGE)[number];
export type Rubrique = (typeof RUBRIQUES)[number];
export type TypeIdentifiant = (typeof TYPES_IDENTIFIANT)[number];

// --- Analyse --------------------------------------------------------------------------
/** Comptes de la chaîne d'analyse, sans aucun contenu. */
export type Bilan = {
  captures: number;
  vides: number;
  ecarteesIdentite: number;
  sansDonneeUtilisateur: number;
  bloquees: number;
  classees: number;
  replis: number;
  /** Parmi les classées : trouvailles où seul le nom correspond. */
  nomSeul: number;
  /** Parmi les classées : trouvailles classées par une règle, sans le modèle. */
  regles?: number;
};

export type EtatAnalyse = {
  etat: "non_lancee" | "en_cours" | "terminee" | "echouee";
  erreur: string | null;
  classement: "ok" | "degrade" | "partiel" | null;
  trouvailles: number;
  faits: number;
  total: number;
  /** Présent une fois l'analyse terminée. */
  bilan?: Bilan;
  /** Présent (vrai) seulement si un service d'IA externe est utilisé (mode démo). */
  fournisseurExterne?: true;
};

export type Trouvaille = {
  id: string;
  domaine: string;
  mode: Mode;
  categorie: Categorie;
  gravite: Niveau;
  probabilite: number;
  statut: StatutTrouvaille;
  extrait: string;
  observeeLe: string;
  publieeLe: string | null;
  /** Seul le nom correspond (homonyme possible) ; absent sinon. */
  nomSeul?: true;
  /** Agent qui a trouvé la capture (utile quand le domaine est inconnu). */
  agent?: string;
  rubrique?: Rubrique;
  /** Code de la règle déterministe qui a classé la trouvaille ; absent si c'est le modèle. */
  regle?: string;
  /** Nom seul venu d'un annuaire ou d'un agrégateur : probablement un homonyme. */
  homonymeProbable?: true;
};

// --- Texte d'origine (affichage au propriétaire seulement, jamais gardé ni envoyé) -----
export type OrigineTrouvaille = {
  texte: string;
  url: string;
  titre: string;
  /** Indices dans `Origines.identifiants` des identifiants retrouvés. */
  identifiants: number[];
};

export type IdentifiantSession = { type: TypeIdentifiant; valeur: string };
export type CompteSession = { plateforme: string | null; url: string | null; nom: string | null };

export const CONTEXTES_RELATION = ["commentaires", "mentions", "textes"] as const;
export type ContexteRelation = (typeof CONTEXTES_RELATION)[number];
/** Une apparition d'un tiers : `personne` est une clé opaque, jamais un nom. */
export type Relation = { plateforme: string; contexte: ContexteRelation; personne: string };

export type Origines = {
  origines: Record<string, OrigineTrouvaille>;
  identifiants: IdentifiantSession[];
  comptes: CompteSession[];
  relations: Relation[];
};

export type Decision = "moi" | "pas_moi";

// --- Fiche ----------------------------------------------------------------------------
export type AttributFiche = {
  type: Attribut;
  centreInteret: Interet | null;
  service: Service | null;
  trouvailles: string[];
  domaines: string[];
  modes: Mode[];
  observeLe: string;
  confiance: number;
};

export type Fiche = {
  jetons: string[];
  attributsSansJeton: Attribut[];
  centresInteret: Interet[];
  services: Service[];
  relations: { type: TypeRelation; mentions: number; trouvailles: number }[];
  scenarios: { code: ScenarioAttaque; types: Attribut[]; explication: string }[];
  attributs: AttributFiche[];
  graphe: {
    noeuds: { id: string; type: string; libelle: string }[];
    aretes: { source: string; cible: string; type: string }[];
  };
  trouvaillesEcartees: number;
  construiteLe: string;
};

// --- Risque ---------------------------------------------------------------------------
export type Action = {
  rang: number;
  code: CodeAction;
  trouvailles: string[];
  effort: Effort;
  gain: number;
};

export type Contribution = {
  trouvaille: string;
  scenario: ScenarioRisque;
  typeDonnee: TypeDonnee;
  points: number;
  statutEr: StatutEr;
};

export type Evaluation = {
  evalueeLe: string;
  statut: StatutRisque;
  score: number;
  niveau: Niveau;
  scenarios: { scenario: ScenarioRisque; score: number; niveau: Niveau }[];
  contributions: Contribution[];
  actions: Action[];
  fraicheurInconnue: number;
  sansPersona: boolean;
  trouvaillesExclues: number;
};

export type PointHistorique = { date: string; score: number; niveau: Niveau };

export type Risque = {
  evaluation: Evaluation;
  historique: PointHistorique[];
  actionsFaites: Action[];
};

// --- Entraînement ---------------------------------------------------------------------
export type IndiceMessage = { code: Indice; champ: ChampIndice; debut: number; fin: number };

export type MessageSimulation = {
  id: string;
  type: TypeSimulation;
  niveau: number;
  lang: LangueSimulation;
  expediteur: string;
  domaine: string;
  objet: string;
  corps: string;
  jetons: string[];
  bandeau: string;
  indices: IndiceMessage[];
  generation: "llm" | "gabarit";
  repli: string | null;
};

export type ReponseMessage = { mode: "apercu"; niveau: number; message: MessageSimulation };

export type CaseCochee = { code: Indice; champ: ChampIndice; debut: number };

export type Debrief = {
  issue: Issue;
  source: "coches" | "evenement";
  indices: (IndiceMessage & { etat: EtatIndice })[];
  recommandations: Recommandation[];
};

export type ReponseResultat = { niveau: number; debrief: Debrief };

export type HistoriqueSimulation = {
  mode: "apercu";
  niveau: number;
  acces: { autorise: boolean; code: string | null };
  resultats: { id: string; type: TypeSimulation; niveau: number; issue: Issue; date: string }[];
};

// --- Vérifier un message --------------------------------------------------------------
export type Verdict = {
  score: number;
  niveau: Niveau;
  signaux: { nom: SignalFraude; famille: "linguistic" | "technical"; points: number; explication: string }[];
  statutLinguistique: "ok" | "unavailable" | "refused";
  statutTechnique: "ok" | "partial" | "unavailable";
  exposition: { trouvaille: string; categorie: Categorie; typeDonnee: string }[];
  recommandations: Recommandation[];
  dejaClique: Recommandation[];
  dureeMs: number;
};

export type DemandeVerification = { texte: string; lang: LangueMessage; sessionId?: string };

// --- Mesures et compte ----------------------------------------------------------------
export type Critere = {
  libelle: string;
  valeur: number | null;
  comparaison: ">=" | "<=" | "==" | null;
  objectif: number | null;
  unite: "%" | "ratio" | "nombre" | "s" | "booleen";
  atteint: boolean | null;
};

export type Rapport = { id: string; titre: string; module: string; date: string | null; criteres: Critere[] };
export type TexteRapport = { id: string; titre: string; texte: string };

export type StatutCompte = { authentification: boolean; connecte: boolean; verifie: boolean; ageVerifie: boolean };
