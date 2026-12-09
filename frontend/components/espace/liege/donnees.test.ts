// Construction du tableau d'exposition à partir des vraies réponses (fiche, trouvailles, risque).
import { describe, expect, it } from "vitest";
import { FICHE, TROUVAILLES, risque, trouvaille } from "../pages/fixtures";
import { construireTableau } from "./donnees";

const ATTRIBUTS = [
  { type: "email" as const, centreInteret: null, service: null, trouvailles: ["t-1"], domaines: ["profils.test"],
    modes: ["public_page" as const], observeLe: "2026-11-02T10:00:00+00:00", confiance: 0.9 },
  { type: "centre_interet" as const, centreInteret: "sport" as const, service: null, trouvailles: ["t-1"],
    domaines: ["profils.test"], modes: ["public_page" as const], observeLe: "2026-11-02T10:00:00+00:00", confiance: 0.7 },
];
const FICHE_COMPLETE = { ...FICHE, attributs: ATTRIBUTS };

describe("construireTableau", () => {
  it("un dossier par famille de trouvailles, dans l'ordre des catégories", () => {
    const t = construireTableau({ trouvailles: TROUVAILLES, fiche: null, risque: null });
    expect(t.dossiers.map((d) => d.titre)).toEqual([
      "Coordonnées", "Ancien compte", "Mot de passe divulgué", "Comment c'est trouvé",
    ]);
    const coordonnees = t.dossiers[0];
    expect(coordonnees.cartes.map((c) => c.titre)).toEqual(["profils.test"]);
    expect(coordonnees.cartes[0].tampon).toEqual({ texte: "moyenne", style: "medium" });
  });

  it("les trouvailles écartées, archivées ou retirées ne sont pas épinglées", () => {
    const t = construireTableau({ trouvailles: [
      trouvaille("a", { statut: "rejected" }), trouvaille("b", { statut: "archived" }),
      trouvaille("c", { statut: "removed" }), trouvaille("d", { statut: "to_review" }),
    ], fiche: null, risque: null });
    const ids = t.dossiers.flatMap((d) => d.cartes).filter((c) => c.detail.type === "trouvaille").map((c) => c.id);
    expect(ids).toEqual(["trouvaille-d"]);
    expect(t.dossiers[0].cartes[0].aVerifier).toBe(true);
  });

  it("dossiers de la fiche : ce qu'elle déduit et les scénarios d'attaque", () => {
    const t = construireTableau({ trouvailles: TROUVAILLES, fiche: FICHE_COMPLETE, risque: null });
    const fiche = t.dossiers.find((d) => d.cle === "fiche");
    expect(fiche?.cartes.map((c) => c.titre)).toEqual(["E-mail", "Centre d'intérêt : Sport"]);
    expect(fiche?.cartes[0].resume).toBe("Trouvé sur profils.test");
    const scenarios = t.dossiers.find((d) => d.cle === "scenarios");
    expect(scenarios?.cartes.map((c) => c.titre)).toEqual([
      "Vous envoyer un message piégé crédible", "Se faire passer pour vous",
    ]);
  });

  it("relations visibles : des comptes seulement", () => {
    const t = construireTableau({ trouvailles: TROUVAILLES, fiche: FICHE, risque: null });
    expect(t.relations).toEqual([{ libelle: "Personnes citées", mentions: 3, trouvailles: 2 }]);
    expect(Object.keys(t.relations[0]).sort()).toEqual(["libelle", "mentions", "trouvailles"]);
  });

  it("sources : un site par carte, avec le nombre de trouvailles", () => {
    const t = construireTableau({ trouvailles: [...TROUVAILLES, trouvaille("t-4", { categorie: "photo" })],
      fiche: null, risque: null });
    const sources = t.dossiers.find((d) => d.cle === "sources");
    expect(sources?.cartes.map((c) => [c.titre, c.resume])).toEqual([
      ["base-fuites.test", "1 trouvaille · Base de fuites"],
      ["forum.test", "1 trouvaille · Page publique"],
      ["profils.test", "2 trouvailles · Page publique"],
    ]);
  });

  it("risque : points de chaque trouvaille, actions qui la concernent, score du polaroïd", () => {
    const t = construireTableau({ trouvailles: TROUVAILLES, fiche: null, risque: risque() });
    const fuite = t.dossiers.flatMap((d) => d.cartes).find((c) => c.id === "trouvaille-t-2");
    expect(fuite?.detail.type === "trouvaille" && fuite.detail.points).toBe(40);
    expect(fuite?.detail.type === "trouvaille" && fuite.detail.actions.map((a) => a.code)).toEqual(["changer_mot_de_passe"]);
    expect(t.score).toEqual({ score: 58, niveau: "high" });
  });

  it("la recherche porte sur le titre, le résumé et les libellés", () => {
    const t = construireTableau({ trouvailles: TROUVAILLES, fiche: null, risque: null });
    const fuite = t.dossiers.flatMap((d) => d.cartes).find((c) => c.id === "trouvaille-t-2");
    expect(fuite?.recherche).toContain("base-fuites.test");
    expect(fuite?.recherche).toContain("mot de passe divulgué");
    expect(fuite?.recherche).toContain("critique");
  });

  it("vide : ni trouvaille épinglée ni fiche", () => {
    const t = construireTableau({ trouvailles: [trouvaille("a", { statut: "rejected" })], fiche: null, risque: null });
    expect(t.dossiers).toEqual([]);
  });
});
