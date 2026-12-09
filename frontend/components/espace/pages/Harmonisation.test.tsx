// Ergonomie des pages : « À vérifier » d'abord, carte unique quand la fiche est maigre,
// graphe aux étiquettes complètes, rapport de qualité lisible. Données inventées.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import type * as T from "../../../src/api/analyseTypes";
import { ETAT_TERMINE, FICHE, RAPPORTS, SESSION, TROUVAILLES, trouvaille } from "./fixtures";
import { Donnees } from "./Donnees";
import { Escroc } from "./Escroc";
import { Qualite } from "./Qualite";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
});
afterEach(cleanup);

describe("Mes données exposées", () => {
  it("les trouvailles à vérifier d'abord, avec leur compteur", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue([...TROUVAILLES, trouvaille("t-4", { domaine: "blog.test", statut: "new" })]);
    render(<Donnees />);
    const table = await screen.findByRole("table");
    const domaines = within(table).getAllByRole("row").slice(1)
      .map((l) => l.querySelector("td")?.firstChild?.textContent);
    expect(domaines.slice(0, 2).sort()).toEqual(["blog.test", "forum.test"]);
    expect(screen.getByText("2 à vérifier")).toBeTruthy();
  });

  it("plus rien à vérifier : le compteur le dit", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES.map((t) => ({ ...t, statut: "confirmed" as const })));
    render(<Donnees />);
    await screen.findByRole("table");
    expect(screen.getByText("Tout est vérifié")).toBeTruthy();
  });

  it("le décompte suit les décisions", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.decider.mockResolvedValue(trouvaille("t-3", { domaine: "forum.test", statut: "confirmed" }));
    render(<Donnees />);
    const ligne = (await screen.findByText("forum.test")).closest("tr") as HTMLElement;
    expect(screen.getByText("1 à vérifier")).toBeTruthy();
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: "C'est moi" })); });
    expect(screen.getByText("Tout est vérifié")).toBeTruthy();
  });

  it("un site non classé est nommé « Site non identifié »", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue([trouvaille("t-9", { domaine: "site_non_classe" })]);
    render(<Donnees />);
    await screen.findByRole("table");
    expect(screen.getByText("Site non identifié")).toBeTruthy();
    expect(screen.queryByText("site_non_classe")).toBeNull();
  });
});

const FICHE_MAIGRE: T.Fiche = {
  ...FICHE,
  jetons: ["<USER_PERSON>"],
  attributsSansJeton: [],
  centresInteret: [],
  services: [],
  relations: [],
  scenarios: [],
  trouvaillesEcartees: 0,
  graphe: {
    noeuds: [
      { id: "utilisateur", type: "utilisateur", libelle: "utilisateur" },
      { id: "attribut-1", type: "attribut", libelle: "nom" },
    ],
    aretes: [{ source: "utilisateur", cible: "attribut-1", type: "expose" }],
  },
};

describe("Ce qu'un escroc sait", () => {
  it("fiche maigre : une seule carte pleine largeur, qui explique et renvoie aux trouvailles", async () => {
    m.fiche.mockResolvedValue(FICHE_MAIGRE);
    render(<Escroc />);
    const carte = await screen.findByRole("region", { name: "Votre fiche (vue masquée)" });
    expect(screen.queryByRole("region", { name: "Carte des liens" })).toBeNull();
    expect(within(carte).getByText(/encore peu d'informations confirmées/)).toBeTruthy();
    expect(within(carte).getByRole("link", { name: "Confirmer mes trouvailles" }).getAttribute("href"))
      .toBe("/espace/donnees");
    expect(within(carte).getByText("Votre nom (masqué)")).toBeTruthy();
  });

  it("aucun scénario : explique pourquoi et quoi faire", async () => {
    m.fiche.mockResolvedValue({ ...FICHE, scenarios: [] });
    render(<Escroc />);
    const carte = await screen.findByRole("region", { name: "Ce qu'un attaquant pourrait faire" });
    expect(within(carte).getByText(/plusieurs informations confirmées se combinent/)).toBeTruthy();
    expect(within(carte).getByRole("link", { name: "Confirmer mes trouvailles" })).toBeTruthy();
  });

  it("graphe : étiquettes complètes, site non classé nommé", async () => {
    const longue = "un-site-avec-un-nom-de-domaine-tres-long.test";
    m.fiche.mockResolvedValue({ ...FICHE, graphe: {
      noeuds: [...FICHE.graphe.noeuds, { id: "source-2", type: "source", libelle: longue },
        { id: "source-3", type: "source", libelle: "site_non_classe" }],
      aretes: [...FICHE.graphe.aretes, { source: "attribut-2", cible: "source-2", type: "trouve_sur" },
        { source: "attribut-2", cible: "source-3", type: "trouve_sur" }],
    } });
    render(<Escroc />);
    const image = await screen.findByRole("img", { name: /Vous, relié à/ });
    const texte = [...image.querySelectorAll("text")].map((t) => t.textContent).join(" ");
    expect(texte.replace(/\s/g, "")).toContain(longue);
    expect(texte).not.toContain("…");
    expect(texte).toContain("Site non identifié");
    expect(texte).not.toContain("site_non_classe");
  });
});

describe("Qualité et preuves", () => {
  it("résumé en 3 chiffres clés", async () => {
    m.evaluations.mockResolvedValue(RAPPORTS);
    render(<Qualite />);
    const resume = await screen.findByRole("region", { name: "En résumé" });
    expect(within(resume).getByText("2").nextSibling?.textContent).toBe("rapports de mesure");
    expect(within(resume).getByText("1 / 2")).toBeTruthy();
    expect(within(resume).getByText("objectifs atteints parmi les critères mesurés")).toBeTruthy();
    expect(within(resume).getByText("1")).toBeTruthy();
  });

  it("phrases claires au lieu de « En attente » et « — »", async () => {
    m.evaluations.mockResolvedValue([{ ...RAPPORTS[1], criteres: [
      ...RAPPORTS[1].criteres,
      { libelle: "Durée moyenne", valeur: 1.2, comparaison: null, objectif: null, unite: "s", atteint: null },
    ] }]);
    render(<Qualite />);
    const lignes = within(await screen.findByRole("table")).getAllByRole("row").slice(1);
    expect(within(lignes[0]).getByText("Pas encore mesuré")).toBeTruthy();
    expect(within(lignes[1]).getByText("Pas d'objectif fixé")).toBeTruthy();
    expect(within(lignes[1]).getByText("Indicateur suivi")).toBeTruthy();
    expect(screen.queryByText("En attente")).toBeNull();
    expect(screen.queryByText("—")).toBeNull();
  });

  it("le rapport est rendu (titres, tableau) et non en texte brut", async () => {
    m.evaluations.mockResolvedValue([RAPPORTS[0]]);
    m.texteEvaluation.mockResolvedValue({ id: "risque", titre: "Score de risque", texte: "# Score de risque\n\n| A | B |\n|---|---|\n| 1 | 2 |\n" });
    render(<Qualite />);
    fireEvent.click(await screen.findByRole("button", { name: "Lire le rapport" }));
    expect(await screen.findByRole("heading", { name: "Score de risque", level: 3 })).toBeTruthy();
    expect(screen.getAllByRole("table")).toHaveLength(2);
    expect(document.querySelector("pre")).toBeNull();
  });
});
