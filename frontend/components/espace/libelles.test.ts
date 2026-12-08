// Chaque code des contrats a un libellé français ; un code inconnu reste lisible.
import { describe, expect, it } from "vitest";
import * as T from "../../src/api/analyseTypes";
import { LIBELLES, libelle } from "./libelles";

const VOCABULAIRES: [keyof typeof LIBELLES, readonly string[]][] = [
  ["niveau", T.NIVEAUX],
  ["categorie", T.CATEGORIES],
  ["statutTrouvaille", T.STATUTS_TROUVAILLE],
  ["mode", T.MODES],
  ["scenarioRisque", T.SCENARIOS_RISQUE],
  ["effort", T.EFFORTS],
  ["action", T.CODES_ACTION],
  ["typeDonnee", T.TYPES_DONNEE],
  ["attribut", T.ATTRIBUTS],
  ["interet", T.INTERETS],
  ["service", T.SERVICES],
  ["scenarioAttaque", T.SCENARIOS_ATTAQUE],
  ["relation", T.TYPES_RELATION],
  ["signal", T.SIGNAUX_FRAUDE],
  ["recommandation", T.RECOMMANDATIONS],
  ["indice", T.INDICES],
  ["issue", T.ISSUES],
  ["typeSimulation", T.TYPES_SIMULATION],
];

describe("libellés", () => {
  it.each(VOCABULAIRES)("%s : un libellé par code", (table, codes) => {
    for (const code of codes) {
      const texte = libelle(table, code);
      expect(texte, `${table}.${code}`).not.toBe(code);
      expect(texte.length).toBeGreaterThan(0);
    }
    expect(Object.keys(LIBELLES[table]).sort()).toEqual([...codes].sort());
  });

  it("un code inconnu est rendu tel quel", () => {
    expect(libelle("signal", "nouveau_signal")).toBe("nouveau_signal");
  });
});
