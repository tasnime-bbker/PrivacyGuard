// Navigation de l'espace, en-tête de page et étapes du parcours ajoutées pour les pages.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErreurApi } from "../../src/api/analyse";
import { EnTetePage } from "./EnTete";
import { Requete, type Requete as TypeRequete } from "./Etats";
import { NavigationEspace, PAGES_ESPACE, PiedEspace } from "./Navigation";

const chemin = vi.hoisted(() => ({ valeur: "/espace/risque" }));
vi.mock("next/navigation", () => ({ usePathname: () => chemin.valeur }));

afterEach(cleanup);

describe("NavigationEspace", () => {
  it("liste les pages de l'espace, en français", () => {
    render(<NavigationEspace />);
    const nav = screen.getByRole("navigation", { name: "Espace d'analyse" });
    const liens = within(nav).getAllByRole("link");
    expect(liens.map((l) => l.textContent)).toEqual(PAGES_ESPACE.map((p) => p.titre));
    expect(liens.map((l) => l.getAttribute("href"))).toEqual(PAGES_ESPACE.map((p) => p.href));
    expect(PAGES_ESPACE.map((p) => p.href)).toEqual([
      "/espace/tableau-de-bord", "/espace/donnees", "/espace/escroc", "/espace/tableau", "/espace/risque", "/espace/actions",
      "/espace/entrainement", "/espace/verifier",
    ]);
  });

  it("« Qualité et preuves » hors du menu, mais accessible par un lien discret en pied de page", () => {
    render(<><NavigationEspace /><PiedEspace /></>);
    const nav = screen.getByRole("navigation", { name: "Espace d'analyse" });
    expect(within(nav).queryByRole("link", { name: /Qualité/ })).toBeNull();
    const pied = screen.getByRole("contentinfo");
    expect(within(pied).getByRole("link", { name: "Qualité et preuves" }).getAttribute("href")).toBe("/espace/qualite");
  });

  it("marque la page courante", () => {
    chemin.valeur = "/espace/risque";
    render(<NavigationEspace />);
    expect(screen.getByRole("link", { name: "Mon risque" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Plan d'action" }).getAttribute("aria-current")).toBeNull();
  });
});

describe("EnTetePage", () => {
  it("titre, sous-titre et aide dépliable, repliée au départ", () => {
    render(<EnTetePage titre="Mon risque" sousTitre="D'où vient votre score"
      aide={{ titre: "Comment lire ce score ?", etapes: ["Première étape", "Deuxième étape"] }} />);
    expect(screen.getByRole("heading", { level: 1, name: "Mon risque" })).toBeTruthy();
    expect(screen.getByText("D'où vient votre score")).toBeTruthy();
    const aide = screen.getByText("Comment lire ce score ?").closest("details");
    expect(aide?.open).toBe(false);
    expect(within(aide as HTMLElement).getAllByRole("listitem")).toHaveLength(2);
  });
});

function etatErreur(code: string): TypeRequete<string> {
  return { etat: "erreur", erreur: new ErreurApi(code, "message du serveur", 409), recharger: vi.fn() };
}

describe("étapes du parcours", () => {
  it("analyse en cours : lien pour la suivre, sans « Réessayer »", () => {
    render(<Requete requete={etatErreur("ANALYSE_EN_COURS")} vide={{ titre: "vide" }}>{() => null}</Requete>);
    expect(screen.getByText("L'analyse de vos résultats est en cours")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Suivre l'analyse" }).getAttribute("href")).toBe("/espace/donnees");
    expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull();
  });

  it("analyse échouée : lien pour la relancer", () => {
    render(<Requete requete={etatErreur("ANALYSE_ECHOUEE")} vide={{ titre: "vide" }}>{() => null}</Requete>);
    expect(screen.getByRole("link", { name: "Relancer l'analyse" }).getAttribute("href")).toBe("/espace/donnees");
  });
});
