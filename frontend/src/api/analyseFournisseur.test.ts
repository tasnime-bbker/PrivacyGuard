// Client : booléen « fournisseur externe actif » de l'état. `fetch` simulé, données inventées.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErreurApi, etatAnalyse } from "./analyse";

function repondre(corps: unknown) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(corps), {
    status: 200, headers: { "Content-Type": "application/json" },
  })));
}

beforeEach(() => window.sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const ETAT = { etat: "terminee", erreur: null, classement: "ok", trouvailles: 1, faits: 1, total: 1 };

describe("fournisseur externe", () => {
  it("lit le booléen fournisseur_externe, présent seulement s'il est vrai", async () => {
    repondre({ ...ETAT, fournisseur_externe: true });
    expect((await etatAnalyse("s1")).fournisseurExterne).toBe(true);
    repondre({ ...ETAT, fournisseur_externe: false });
    expect("fournisseurExterne" in (await etatAnalyse("s1"))).toBe(false);
    repondre(ETAT);
    expect("fournisseurExterne" in (await etatAnalyse("s1"))).toBe(false);
  });

  it("refuse une valeur qui n'est pas un booléen", async () => {
    repondre({ ...ETAT, fournisseur_externe: "https://intermediaire.example" });
    expect(await etatAnalyse("s1").catch((e) => e)).toBeInstanceOf(ErreurApi);
  });
});
