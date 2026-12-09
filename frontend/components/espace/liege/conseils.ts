// Conseils fixes : ce que la personne peut faire elle-même. Textes d'interface, aucune donnée.
import type { Categorie, ScenarioAttaque } from "../../../src/api/analyseTypes";

export const PROTECTION: Record<ScenarioAttaque, string> = {
  usurpation_identite: "Rendez vos profils privés et signalez tout faux compte à votre nom.",
  hameconnage_cible: "Méfiez-vous des messages qui vous connaissent trop bien et entraînez-vous à les repérer.",
  reinitialisation_compte: "Utilisez un mot de passe différent par compte et activez la double authentification.",
  harcelement: "Limitez ce qui est public, bloquez et signalez les comptes qui vous importunent.",
};

export const CONSEIL_CATEGORIE: Record<Categorie, string> = {
  contact: "Retirez vos coordonnées de la page, ou demandez au site de les masquer.",
  identity: "Limitez ce que la page montre de vous, ou demandez son déréférencement.",
  photo: "Demandez l'effacement de la photo, ou rendez-la privée.",
  old_account: "Fermez l'ancien compte, ou videz-le de vos informations.",
  leaked_password: "Changez ce mot de passe partout où il sert, puis activez la double authentification.",
  other: "Vérifiez ce que la page montre et demandez son retrait si besoin.",
};

export const CONSEIL_ATTRIBUT = "Rendez cette information privée là où elle apparaît, ou demandez son retrait.";
