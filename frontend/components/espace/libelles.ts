// Libellés français des codes des contrats. Les pages n'affichent jamais un code brut :
// elles passent par `libelle()`, qui rend lisible un code inconnu.
import type * as T from "../../src/api/analyseTypes";

type Table<C extends string> = Record<C, string>;

const niveau: Table<T.Niveau> = { low: "Faible", medium: "Moyen", high: "Élevé", critical: "Critique" };

const categorie: Table<T.Categorie> = {
  contact: "Coordonnées",
  identity: "Identité",
  photo: "Photo",
  old_account: "Ancien compte",
  leaked_password: "Mot de passe divulgué",
  other: "Autre",
};

/** Rubriques de l'espace : elles précisent la catégorie du contrat sans la changer. */
const rubrique: Table<T.Rubrique> = {
  comptes: "Compte en ligne",
  ancien_compte: "Ancien compte",
  coordonnees: "Coordonnées",
  lieux: "Lieux",
  etudes_travail: "Études et travail",
  agenda: "Événement",
  photos: "Photo",
  proches: "Proches",
  fuites: "Fuite de données",
  identite: "Identité",
  autre: "Autre",
};

const statutTrouvaille: Table<T.StatutTrouvaille> = {
  new: "Nouvelle",
  to_review: "À vérifier",
  confirmed: "Confirmée",
  rejected: "Pas moi",
  archived: "Archivée",
  removed: "Retirée",
};

const mode: Table<T.Mode> = {
  search_api: "Moteur de recherche",
  public_page: "Page publique",
  export_import: "Export importé",
  oauth: "Compte connecté",
  breach_api: "Base de fuites",
};

const scenarioRisque: Table<T.ScenarioRisque> = {
  usurpation: "Usurpation d'identité",
  phishing_cible: "Hameçonnage ciblé",
  harcelement: "Harcèlement",
  reputation: "Atteinte à la réputation",
  fraude_financiere: "Fraude financière",
};

const effort: Table<T.Effort> = { faible: "Facile", moyen: "Moyen", eleve: "Long" };

const action: Table<T.CodeAction> = {
  changer_mot_de_passe: "Changer le mot de passe",
  demander_dereferencement: "Demander le déréférencement",
  supprimer_compte: "Supprimer le compte",
  demander_effacement: "Demander l'effacement",
};

const typeDonnee: Table<T.TypeDonnee> = {
  mot_de_passe: "Mot de passe",
  identite: "Identité",
  photo: "Photo",
  coordonnee: "Coordonnées",
  ancien_compte: "Ancien compte",
  autre: "Autre",
  nom: "Nom",
  email: "E-mail",
  telephone: "Téléphone",
  pseudo: "Pseudo",
  ville: "Ville",
  employeur: "Employeur",
  etablissement: "Établissement",
  centre_interet: "Centre d'intérêt",
  service_utilise: "Service utilisé",
};

const attribut: Table<T.Attribut> = {
  nom: "Nom",
  email: "E-mail",
  telephone: "Téléphone",
  pseudo: "Pseudo",
  ville: "Ville",
  employeur: "Employeur",
  etablissement: "Établissement",
  centre_interet: "Centre d'intérêt",
  service_utilise: "Service utilisé",
};

const interet: Table<T.Interet> = {
  sport: "Sport",
  musique: "Musique",
  cinema_series: "Cinéma et séries",
  lecture: "Lecture",
  jeux_video: "Jeux vidéo",
  voyage: "Voyage",
  cuisine: "Cuisine",
  technologie: "Technologie",
  photographie: "Photographie",
  art: "Art",
  mode: "Mode",
  nature: "Nature",
  automobile: "Automobile",
  bricolage: "Bricolage",
  animaux: "Animaux",
};

const service: Table<T.Service> = {
  reseau_social: "Réseau social",
  reseau_professionnel: "Réseau professionnel",
  messagerie: "Messagerie",
  depot_code: "Dépôt de code",
  forum_technique: "Forum technique",
  commerce_en_ligne: "Commerce en ligne",
  streaming: "Streaming",
  jeu_en_ligne: "Jeu en ligne",
  annuaire: "Annuaire",
  emploi: "Emploi",
  blog: "Blog",
  partage_photo: "Partage de photos",
  formation_en_ligne: "Formation en ligne",
};

const scenarioAttaque: Table<T.ScenarioAttaque> = {
  usurpation_identite: "Se faire passer pour vous",
  hameconnage_cible: "Vous envoyer un message piégé crédible",
  reinitialisation_compte: "Prendre le contrôle d'un compte",
  harcelement: "Vous harceler",
};

const relation: Table<T.TypeRelation> = {
  PERSON: "Personnes citées",
  EMAIL: "Adresses e-mail de tiers",
  PHONE: "Numéros de tiers",
  HANDLE: "Pseudos de tiers",
  IBAN: "Comptes bancaires de tiers",
  ADDRESS: "Adresses de tiers",
};

const signal: Table<T.SignalFraude> = {
  urgence: "Urgence pressante",
  autorite: "Se réclame d'une autorité",
  demande_identifiants: "Demande vos identifiants",
  demande_paiement: "Demande un paiement",
  usurpation: "Se fait passer pour quelqu'un",
  promesse_irrealiste: "Promesse trop belle",
  secret_ou_isolement: "Demande le secret",
  identifiants_dans_url: "Identifiants dans le lien",
  ressemble_marque_connue: "Imite une marque connue",
  hote_mixte_ou_idn: "Adresse de site trompeuse",
  hote_invalide: "Adresse de site invalide",
  reply_to_different: "Réponse envoyée ailleurs",
  authentification_declaree_en_echec: "Expéditeur non authentifié",
  url_non_chiffree: "Lien non sécurisé (http)",
};

const recommandation: Table<T.Recommandation> = {
  ne_pas_cliquer: "Ne cliquez sur aucun lien",
  ne_pas_repondre: "Ne répondez pas",
  verifier_par_canal_officiel: "Vérifiez par un canal officiel",
  signaler_message: "Signalez le message",
  supprimer_message: "Supprimez le message",
  changer_mot_de_passe: "Changez votre mot de passe",
  activer_double_authentification: "Activez la double authentification",
  deconnecter_sessions: "Déconnectez vos sessions ouvertes",
  contacter_banque: "Contactez votre banque",
  analyser_appareil: "Analysez votre appareil",
  surveiller_comptes: "Surveillez vos comptes",
};

const indice: Table<T.Indice> = {
  urgence: "Urgence",
  autorite: "Autorité",
  demande_identifiants: "Demande d'identifiants",
  demande_paiement: "Demande de paiement",
  promesse_irrealiste: "Promesse irréaliste",
  secret_ou_isolement: "Secret ou isolement",
  salutation_generique: "Salutation générique",
  domaine_incoherent: "Domaine incohérent",
  expediteur_inattendu: "Expéditeur inattendu",
  faute_langue: "Faute de langue",
  menace_sanction: "Menace de sanction",
  piece_jointe_inattendue: "Pièce jointe inattendue",
  code_qr_inattendu: "Code QR inattendu",
  personnalisation_trompeuse: "Personnalisation trompeuse",
};

const issue: Table<T.Issue> = { signale: "Signalé", clique: "Cliqué", ignore: "Ignoré" };

const typeSimulation: Table<T.TypeSimulation> = {
  colis: "Colis",
  banque_fictive: "Banque",
  support_technique: "Support technique",
  offre_emploi: "Offre d'emploi",
  reseau_social: "Réseau social",
  remboursement: "Remboursement",
  fausse_facture: "Facture",
  code_qr: "Code QR",
};

export const LIBELLES = {
  niveau, categorie, rubrique, statutTrouvaille, mode, scenarioRisque, effort, action, typeDonnee, attribut, interet,
  service, scenarioAttaque, relation, signal, recommandation, indice, issue, typeSimulation,
} as const;

/** « nouveau_service_web » → « Nouveau service web » : un code inconnu reste lisible. */
function lisible(code: string): string {
  const texte = code.replace(/[_-]+/g, " ").trim();
  return texte ? texte.charAt(0).toUpperCase() + texte.slice(1) : code;
}

/** Libellé français d'un code ; un code inconnu est rendu lisible, jamais brut. */
export function libelle(table: keyof typeof LIBELLES, code: string): string {
  return (LIBELLES[table] as Record<string, string>)[code] ?? lisible(code);
}

/** Ce qu'on affiche comme « catégorie » : la rubrique si elle existe, la catégorie du contrat sinon. */
export function libelleCategorie(t: { categorie: T.Categorie; rubrique?: T.Rubrique }): string {
  return t.rubrique ? libelle("rubrique", t.rubrique) : libelle("categorie", t.categorie);
}
