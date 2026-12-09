// Client de l'espace d'analyse : conversion des réponses et gestion des erreurs.
// `fetch` est simulé ; toutes les données sont inventées.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  actionFaite,
  analyserMessage,
  decider,
  ErreurApi,
  etatAnalyse,
  evaluations,
  fiche,
  historiqueSimulation,
  lancerAnalyse,
  messageSimulation,
  resultatSimulation,
  risque,
  sessionCourante,
  simuler,
  statutCompte,
  texteEvaluation,
  trouvailles,
} from "./analyse";

type Appel = { url: string; init: RequestInit };
let appels: Appel[];

function repondre(statut: number, corps: unknown) {
  const fetchSimule = vi.fn(async (url: string, init: RequestInit) => {
    appels.push({ url, init });
    return new Response(corps === undefined ? "" : JSON.stringify(corps), {
      status: statut,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchSimule);
  return fetchSimule;
}

beforeEach(() => {
  appels = [];
  window.sessionStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

const SCENARIOS = ["usurpation", "phishing_cible", "harcelement", "reputation", "fraude_financiere"];

function evaluationBrute(score = 63) {
  return {
    user_id: "00000000-0000-0000-0000-00000000b001",
    assessed_at: "2026-12-08T10:00:00Z",
    bareme_version: "exposition-v1",
    status: "ok",
    global_score: score,
    level: score >= 50 ? "high" : "medium",
    scenarios: SCENARIOS.map((scenario, i) => ({ scenario, score: Math.max(0, score - i * 10), level: "medium" })),
    contributions: [{
      finding_id: "t-amont-dork-0001", er_status: "confirmed", er_confidence: 0.9, visibility: 1,
      freshness: 1, freshness_known: false, data_types: ["coordonnee", "email"],
      scenario: "phishing_cible", data_type: "email", sensitivity: 0.6, exploitability: 0.9,
      risk: 0.4, points: 41.2, per_scenario: [],
    }],
    actions: [{
      rank: 1, code: "demander_dereferencement", finding_ids: ["t-amont-dork-0001"], effort: "moyen",
      gain: 12.5, gains_by_scenario: [],
    }],
    flags: { fraicheur_inconnue: 1, sans_persona: false },
    excluded_findings: 0,
  };
}

describe("session", () => {
  it("lit la session de la collecte de A", () => {
    window.sessionStorage.setItem("privacyGuardSession", "s-fictive");
    expect(sessionCourante()).toBe("s-fictive");
  });

  it("refuse sans session, avec un code explicite", () => {
    expect(() => sessionCourante()).toThrow(ErreurApi);
    try { sessionCourante(); } catch (e) { expect((e as ErreurApi).code).toBe("SESSION_ABSENTE"); }
  });
});

describe("erreurs", () => {
  it("garde le code et le message du backend", async () => {
    repondre(409, { error: { code: "ANALYSE_NON_LANCEE", message: "Pas encore lancée." } });
    const erreur = await trouvailles("s1").catch((e) => e);
    expect(erreur).toBeInstanceOf(ErreurApi);
    expect(erreur).toMatchObject({ code: "ANALYSE_NON_LANCEE", message: "Pas encore lancée.", statut: 409 });
  });

  it("donne un code et un message français si le corps n'en a pas", async () => {
    repondre(500, undefined);
    const erreur = await etatAnalyse("s1").catch((e) => e);
    expect(erreur).toMatchObject({ code: "HTTP_500", statut: 500 });
    expect(erreur.message).toMatch(/serveur/i);
  });

  it("traduit une erreur de validation de FastAPI", async () => {
    repondre(422, { detail: [{ msg: "field required" }] });
    const erreur = await decider("s1", "t-1", "moi").catch((e) => e);
    expect(erreur).toMatchObject({ code: "REQUETE_INVALIDE", statut: 422 });
    expect(erreur.message).not.toMatch(/field required/);
  });

  it("signale un serveur injoignable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const erreur = await etatAnalyse("s1").catch((e) => e);
    expect(erreur).toMatchObject({ code: "RESEAU", statut: 0 });
  });

  it("refuse une réponse mal formée", async () => {
    repondre(200, { trouvailles: [{ id: "t-1", gravite: "extreme" }] });
    const erreur = await trouvailles("s1").catch((e) => e);
    expect(erreur).toMatchObject({ code: "REPONSE_INVALIDE" });
  });
});

describe("analyse", () => {
  it("lance l'analyse et lit son état", async () => {
    repondre(202, { etat: "en_cours", erreur: null, classement: null, trouvailles: 0, faits: 2, total: 9 });
    const etat = await lancerAnalyse("s/1");
    expect(appels[0].url).toBe("/api/analyse/s%2F1");
    expect(appels[0].init.method).toBe("POST");
    expect(etat).toEqual({ etat: "en_cours", erreur: null, classement: null, trouvailles: 0, faits: 2, total: 9 });
  });

  it("convertit les trouvailles", async () => {
    repondre(200, { trouvailles: [{
      id: "t-1", domaine: "annuaire.example", mode: "public_page", categorie: "contact", gravite: "high",
      probabilite: 0.72, statut: "to_review", extrait: "Contact : <USER_EMAIL>",
      observee_le: "2026-12-01T10:00:00+00:00", publiee_le: null,
    }] });
    expect(await trouvailles("s1")).toEqual([{
      id: "t-1", domaine: "annuaire.example", mode: "public_page", categorie: "contact", gravite: "high",
      probabilite: 0.72, statut: "to_review", extrait: "Contact : <USER_EMAIL>",
      observeeLe: "2026-12-01T10:00:00+00:00", publieeLe: null,
    }]);
  });

  it("envoie la décision", async () => {
    repondre(200, {
      id: "t-1", domaine: "annuaire.example", mode: "public_page", categorie: "contact", gravite: "high",
      probabilite: 0.72, statut: "confirmed", extrait: "<USER_EMAIL>", observee_le: "2026-12-01T10:00:00Z",
      publiee_le: null,
    });
    const t = await decider("s1", "t-1", "pas_moi");
    expect(appels[0].url).toBe("/api/analyse/s1/trouvailles/t-1/decision");
    expect(appels[0].init.method).toBe("PUT");
    expect(JSON.parse(String(appels[0].init.body))).toEqual({ decision: "pas_moi" });
    expect(t.statut).toBe("confirmed");
  });

  it("convertit la fiche masquée", async () => {
    repondre(200, {
      jetons: ["<USER_PERSON>", "<USER_EMAIL>"], attributs_sans_jeton: ["ville"], centres_interet: ["sport"],
      services: ["blog"], relations: [{ type: "PERSON", mentions: 3, trouvailles: 2 }],
      scenarios: [{ code: "hameconnage_cible", types: ["email", "nom"], explication: "Un message ciblé." }],
      attributs: [{ type: "email", centre_interet: null, service: null, trouvailles: ["t-1"],
        domaines: ["annuaire.example"], modes: ["public_page"], observe_le: "2026-12-01T10:00:00Z", confiance: 0.9 }],
      graphe: { noeuds: [{ id: "u", type: "utilisateur", libelle: "vous" }], aretes: [] },
      trouvailles_ecartees: 1, construite_le: "2026-12-08T10:00:00Z",
    });
    const f = await fiche("s1");
    expect(f.jetons).toEqual(["<USER_PERSON>", "<USER_EMAIL>"]);
    expect(f.attributsSansJeton).toEqual(["ville"]);
    expect(f.relations).toEqual([{ type: "PERSON", mentions: 3, trouvailles: 2 }]);
    expect(f.scenarios[0]).toEqual({ code: "hameconnage_cible", types: ["email", "nom"], explication: "Un message ciblé." });
    expect(f.attributs[0]).toMatchObject({ type: "email", trouvailles: ["t-1"], observeLe: "2026-12-01T10:00:00Z", confiance: 0.9 });
    expect(f.graphe.noeuds).toEqual([{ id: "u", type: "utilisateur", libelle: "vous" }]);
    expect(f.trouvaillesEcartees).toBe(1);
  });

  it("convertit le risque, son historique et les actions faites", async () => {
    repondre(200, {
      evaluation: evaluationBrute(),
      historique: [{ date: "2026-12-08T10:00:00Z", score: 63, niveau: "high" }],
      actions_faites: [],
    });
    const r = await risque("s1");
    expect(r.evaluation).toMatchObject({ score: 63, niveau: "high", statut: "ok", sansPersona: false, fraicheurInconnue: 1 });
    expect(r.evaluation.scenarios.map((s) => s.scenario)).toEqual(SCENARIOS);
    expect(r.evaluation.contributions[0]).toEqual({
      trouvaille: "t-amont-dork-0001", scenario: "phishing_cible", typeDonnee: "email", points: 41.2, statutEr: "confirmed",
    });
    expect(r.evaluation.actions[0]).toEqual({
      rang: 1, code: "demander_dereferencement", trouvailles: ["t-amont-dork-0001"], effort: "moyen", gain: 12.5,
    });
    expect(r.historique).toEqual([{ date: "2026-12-08T10:00:00Z", score: 63, niveau: "high" }]);
  });

  it("simule des actions sans rien enregistrer, puis marque une action faite", async () => {
    repondre(200, evaluationBrute(40));
    const simulee = await simuler("s1", [1, 2]);
    expect(JSON.parse(String(appels[0].init.body))).toEqual({ rangs: [1, 2] });
    expect(simulee.score).toBe(40);

    repondre(200, { evaluation: evaluationBrute(50), historique: [], actions_faites: [evaluationBrute().actions[0]] });
    const apres = await actionFaite("s1", 1);
    expect(appels[1].url).toBe("/api/analyse/s1/actions/1/fait");
    expect(apres.actionsFaites).toHaveLength(1);
  });
});

describe("entraînement", () => {
  const messageBrut = {
    simulation_id: "sim-test-0001", user_id: "00000000-0000-0000-0000-00000000b001",
    templates_version: "simulation-v1", templates_fingerprint: "a".repeat(64), generated_at: "2026-12-08T10:00:00Z",
    scenario_type: "colis", difficulty: 2, lang: "fr", sender_display: "Colis Lumen",
    sender_domain: "colis-lumen.test", subject: "Colis en attente",
    body: "[SIMULATION] Exercice.\n\nBonjour <USER_PERSON>, cliquez : {lien_entrainement}",
    tokens_used: ["<USER_PERSON>"],
    marker: { header_name: "X-PrivacyGuard-Simulation", header_value: "sim-test-0001", banner: "[SIMULATION] Exercice." },
    clues: [{ code: "urgence", field: "subject", start: 0, end: 5 }],
    generation: "gabarit", fallback_reason: "indisponible", model: null,
  };

  it("convertit le message d'aperçu", async () => {
    repondre(200, { mode: "apercu", niveau: 2, message: messageBrut });
    const r = await messageSimulation("s1", "fr", ["nom", "email"]);
    expect(JSON.parse(String(appels[0].init.body))).toEqual({ lang: "fr", autorises: ["nom", "email"] });
    expect(r.mode).toBe("apercu");
    expect(r.message).toEqual({
      id: "sim-test-0001", type: "colis", niveau: 2, lang: "fr", expediteur: "Colis Lumen", domaine: "colis-lumen.test",
      objet: "Colis en attente", corps: messageBrut.body, jetons: ["<USER_PERSON>"], bandeau: "[SIMULATION] Exercice.",
      indices: [{ code: "urgence", champ: "subject", debut: 0, fin: 5 }], generation: "gabarit", repli: "indisponible",
    });
  });

  it("envoie le résultat et lit le débrief", async () => {
    repondre(200, { niveau: 1, debrief: {
      simulation_id: "sim-test-0001", outcome: "signale", source: "coches",
      clues: [{ code: "urgence", field: "subject", start: 0, end: 5, state: "repere" }],
      recommendations: ["signaler_message"],
    } });
    const r = await resultatSimulation("s1", "sim-test-0001", "signale", [{ code: "urgence", champ: "subject", debut: 0 }]);
    expect(JSON.parse(String(appels[0].init.body))).toEqual({
      issue: "signale", indices: [{ code: "urgence", champ: "subject", debut: 0 }],
    });
    expect(r).toEqual({ niveau: 1, debrief: {
      issue: "signale", source: "coches", indices: [{ code: "urgence", champ: "subject", debut: 0, fin: 5, etat: "repere" }],
      recommandations: ["signaler_message"],
    } });
  });

  it("lit l'historique et l'état de l'accès", async () => {
    repondre(200, { mode: "apercu", niveau: 1, acces: { autorise: false, code: "CONSENTEMENT_ABSENT" }, resultats: [
      { simulation_id: "sim-test-0001", type: "colis", niveau: 1, issue: "ignore", date: "2026-12-08T10:00:00Z" },
    ] });
    const h = await historiqueSimulation("s1");
    expect(h.acces).toEqual({ autorise: false, code: "CONSENTEMENT_ABSENT" });
    expect(h.resultats[0]).toEqual({ id: "sim-test-0001", type: "colis", niveau: 1, issue: "ignore", date: "2026-12-08T10:00:00Z" });
  });
});

describe("vérifier un message", () => {
  it("convertit le verdict", async () => {
    repondre(200, {
      analysis_id: "a1", analysed_at: "2026-12-08T10:00:00Z", bareme_version: "v2", score: 72, level: "high",
      signals: [{ name: "urgence", family: "linguistic", points: 20, explanation: "Ton pressant." }],
      linguistic_status: "ok", technical_status: "unavailable",
      exposure: [{ finding_id: "t-1", category: "contact", identifier_type: "EMAIL" }],
      recommendations: ["ne_pas_cliquer"], already_clicked: ["changer_mot_de_passe"], model: "qwen2.5:7b", duration_ms: 1200,
    });
    const v = await analyserMessage({ texte: "Message suspect inventé", lang: "fr", sessionId: "s1" });
    expect(JSON.parse(String(appels[0].init.body))).toEqual({ texte: "Message suspect inventé", lang: "fr", session_id: "s1" });
    expect(v).toEqual({
      score: 72, niveau: "high",
      signaux: [{ nom: "urgence", famille: "linguistic", points: 20, explication: "Ton pressant." }],
      statutLinguistique: "ok", statutTechnique: "unavailable",
      exposition: [{ trouvaille: "t-1", categorie: "contact", typeDonnee: "EMAIL" }],
      recommandations: ["ne_pas_cliquer"], dejaClique: ["changer_mot_de_passe"], dureeMs: 1200,
    });
  });

  it("n'envoie pas de session quand il n'y en a pas", async () => {
    repondre(503, { error: { code: "MASQUAGE_INDISPONIBLE", message: "Masquage absent." } });
    const erreur = await analyserMessage({ texte: "x", lang: "fr" }).catch((e) => e);
    expect(JSON.parse(String(appels[0].init.body))).toEqual({ texte: "x", lang: "fr" });
    expect(erreur.code).toBe("MASQUAGE_INDISPONIBLE");
  });
});

describe("mesures et compte", () => {
  it("convertit les rapports", async () => {
    repondre(200, { rapports: [{ id: "fraude", titre: "Vérification de message", module: "Fraude", date: null, criteres: [
      { libelle: "F1 global", valeur: 0.76, comparaison: ">=", objectif: 0.9, unite: "ratio", atteint: false },
      { libelle: "Rappel", valeur: null, comparaison: null, objectif: null, unite: "ratio", atteint: null },
    ] }] });
    const r = await evaluations();
    expect(r[0].criteres[0]).toEqual({ libelle: "F1 global", valeur: 0.76, comparaison: ">=", objectif: 0.9, unite: "ratio", atteint: false });
    expect(r[0].criteres[1].atteint).toBeNull();
  });

  it("lit le texte d'un rapport", async () => {
    repondre(200, { id: "fraude", titre: "Vérification de message", texte: "# Titre" });
    expect(await texteEvaluation("fraude")).toEqual({ id: "fraude", titre: "Vérification de message", texte: "# Titre" });
    expect(appels[0].url).toBe("/api/evaluations/fraude");
  });

  it("lit le statut du compte", async () => {
    repondre(200, { enabled: false });
    expect(await statutCompte()).toEqual({ authentification: false, connecte: false, verifie: false, ageVerifie: false });
    repondre(200, { enabled: true, signed_in: true, verified: true, email: "x@exemple.test", role: "user", age_verified: true });
    expect(await statutCompte()).toEqual({ authentification: true, connecte: true, verifie: true, ageVerifie: true });
  });
});
