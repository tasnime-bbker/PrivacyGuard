// Nom de source centralisé (jamais « inconnu.local ») et libellé de catégorie par rubrique.
// Données INVENTÉES uniquement (domaines .example / .test).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { nomSite, nomSource } from "./format";
import { libelle, libelleCategorie } from "./libelles";
import { construireTableau } from "./liege/donnees";
import { evaluation, trouvaille } from "./pages/fixtures";
import { poids } from "./pages/Risque";
import { actionsDistinctes } from "./pages/TableauDeBord";

const AGENT = "IDCrawl · Public Records";
const SANS_DOMAINE = trouvaille("t-1", { domaine: "inconnu.local", agent: AGENT, categorie: "contact" });

describe("nomSource", () => {
  it("l'agent remplace un domaine inconnu ; un domaine connu reste", () => {
    expect(nomSource(SANS_DOMAINE)).toBe(AGENT);
    expect(nomSource({ domaine: "inconnu.local" })).toBe("Source non identifiée");
    expect(nomSource({ domaine: "site_non_classe" })).toBe("Site non identifié");
    expect(nomSource({ domaine: "annuaire.example", agent: "Recherche web" })).toBe("annuaire.example");
    expect(nomSite("inconnu.local")).toBe("Source non identifiée");
  });

  it("Mon risque, Plan d'action et tableau d'exposition n'affichent jamais inconnu.local", () => {
    const liste = [SANS_DOMAINE, trouvaille("t-2", { domaine: "base-fuites.test" })];
    expect(poids(evaluation(), liste).map((p) => p.libelle).join(" ")).not.toContain("inconnu.local");
    expect(poids(evaluation(), liste).find((p) => p.id === "t-1")?.libelle).toContain(AGENT);
    const plan = actionsDistinctes(evaluation().actions, liste);
    expect(plan.flatMap((a) => a.sites)).toContain(AGENT);
    const tableau = construireTableau({ trouvailles: liste, fiche: null, risque: null });
    const cartes = tableau.dossiers.flatMap((d) => d.cartes);
    expect(cartes.map((c) => c.titre)).toContain(AGENT);
    expect(JSON.stringify(cartes.map((c) => [c.titre, c.resume]))).not.toContain("inconnu.local");
  });

  it("aucun composant de l'espace n'affiche un domaine de trouvaille sans passer par nomSource", () => {
    const fichiers: string[] = [];
    const parcourir = (dossier: string) => {
      for (const nom of readdirSync(dossier)) {
        const chemin = join(dossier, nom);
        if (statSync(chemin).isDirectory()) parcourir(chemin);
        else if (/\.tsx?$/.test(nom) && !/\.test\./.test(nom) && nom !== "format.ts") fichiers.push(chemin);
      }
    };
    parcourir(join(__dirname));
    const fautifs = fichiers.filter((f) => /nomSite\(\s*t\.domaine\s*\)|\{\s*t\.domaine\s*\}/.test(readFileSync(f, "utf-8")));
    expect(fautifs).toEqual([]);
  });
});

describe("libelleCategorie", () => {
  it("la rubrique quand elle existe, la catégorie du contrat sinon", () => {
    expect(libelleCategorie(trouvaille("a", { categorie: "identity", rubrique: "comptes" }))).toBe("Compte en ligne");
    expect(libelleCategorie(trouvaille("a", { categorie: "other", rubrique: "agenda" }))).toBe("Événement");
    expect(libelleCategorie(trouvaille("a", { categorie: "old_account" }))).toBe("Ancien compte");
  });

  it("old_account garde son libellé « Ancien compte »", () => {
    expect(libelle("categorie", "old_account")).toBe("Ancien compte");
    expect(libelleCategorie(trouvaille("a", { categorie: "old_account", rubrique: "ancien_compte" }))).toBe("Ancien compte");
  });
});
