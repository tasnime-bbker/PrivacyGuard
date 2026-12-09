// Client : marque « nom_seul » des trouvailles et bilan (comptes seuls) de l'état.
// `fetch` est simulé ; toutes les données sont inventées.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErreurApi, etatAnalyse, trouvailles } from "./analyse";

function repondre(corps: unknown) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(corps), {
    status: 200, headers: { "Content-Type": "application/json" },
  })));
}

beforeEach(() => window.sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const BRUTE = {
  id: "t-1", domaine: "club.example", mode: "search_api", categorie: "identity", gravite: "low",
  probabilite: 0, statut: "to_review", extrait: "<USER_PERSON> a rejoint le club.",
  observee_le: "2026-12-01T10:00:00+00:00", publiee_le: null,
};

const BILAN = {
  captures: 10, vides: 0, ecartees_identite: 1, sans_donnee_utilisateur: 0, bloquees: 0,
  classees: 9, replis: 0, nom_seul: 9,
};

describe("nom_seul", () => {
  it("lit la marque nom_seul quand elle est présente", async () => {
    repondre({ trouvailles: [{ ...BRUTE, nom_seul: true }, { ...BRUTE, id: "t-2" }] });
    const [marquee, ordinaire] = await trouvailles("s1");
    expect(marquee.nomSeul).toBe(true);
    expect("nomSeul" in ordinaire).toBe(false);
  });

  it("refuse une marque mal formée", async () => {
    repondre({ trouvailles: [{ ...BRUTE, nom_seul: "oui" }] });
    expect(await trouvailles("s1").catch((e) => e)).toBeInstanceOf(ErreurApi);
  });
});

describe("bilan de l'état", () => {
  it("convertit le bilan en comptes", async () => {
    repondre({ etat: "terminee", erreur: null, classement: "ok", trouvailles: 9, faits: 10, total: 10, bilan: BILAN });
    expect((await etatAnalyse("s1")).bilan).toEqual({
      captures: 10, vides: 0, ecarteesIdentite: 1, sansDonneeUtilisateur: 0, bloquees: 0,
      classees: 9, replis: 0, nomSeul: 9,
    });
  });

  it("sans bilan (analyse non lancée) : pas de champ", async () => {
    repondre({ etat: "non_lancee", erreur: null, classement: null, trouvailles: 0, faits: 0, total: 0, bilan: null });
    expect("bilan" in (await etatAnalyse("s1"))).toBe(false);
  });

  it("refuse un bilan mal formé", async () => {
    repondre({ etat: "terminee", erreur: null, classement: "ok", trouvailles: 0, faits: 1, total: 1,
      bilan: { ...BILAN, captures: "dix" } });
    expect(await etatAnalyse("s1").catch((e) => e)).toBeInstanceOf(ErreurApi);
  });
});
