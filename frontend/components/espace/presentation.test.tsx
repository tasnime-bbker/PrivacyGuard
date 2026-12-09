// Présentation pour un non-technicien : jetons lisibles, sites nommés, aide repliée, rapport
// Markdown rendu. Données inventées.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { EnTetePage } from "./EnTete";
import { nomSite } from "./format";
import { Jeton, TexteMasque } from "./Jeton";
import { libelle } from "./libelles";
import { Markdown } from "./Markdown";

afterEach(cleanup);

describe("jetons : une pastille lisible, jamais de valeur", () => {
  it("affiche ce que le jeton cache, sans le code technique", () => {
    render(<Jeton valeur="<USER_PERSON>" />);
    const pastille = screen.getByText("Votre nom (masqué)");
    expect(pastille.getAttribute("data-jeton")).toBe("<USER_PERSON>");
    expect(document.body.textContent).not.toContain("<USER_PERSON>");
  });

  it("numérote les tiers pour les distinguer", () => {
    render(<TexteMasque texte="<OTHER_PERSON_1> écrit à <OTHER_PERSON_2>" />);
    expect(screen.getByText("Nom d'une autre personne n°1 (masqué)")).toBeTruthy();
    expect(screen.getByText("Nom d'une autre personne n°2 (masqué)")).toBeTruthy();
  });

  it("un jeton inconnu reste masqué", () => {
    render(<Jeton valeur="<USER_PASSPORT>" />);
    expect(screen.getByText("Donnée masquée")).toBeTruthy();
  });
});

describe("noms et libellés", () => {
  it("un site non classé est « Site non identifié »", () => {
    expect(nomSite("site_non_classe")).toBe("Site non identifié");
    expect(nomSite("annuaire.example")).toBe("annuaire.example");
  });

  it("un code inconnu devient une phrase lisible", () => {
    expect(libelle("service", "nouveau_service_web")).toBe("Nouveau service web");
  });
});

describe("en-tête de page", () => {
  it("aide repliée par défaut, une ligne d'aide visible sous le titre", () => {
    render(<EnTetePage titre="Mon risque" sousTitre="D'où vient votre score" aide={{
      titre: "Que faire sur cette page ?", etapes: ["Lire le score", "Ouvrir le détail"] }} />);
    expect(screen.getByRole("heading", { level: 1, name: "Mon risque" })).toBeTruthy();
    expect(screen.getByText("D'où vient votre score")).toBeTruthy();
    const aide = screen.getByText("Que faire sur cette page ?").closest("details") as HTMLDetailsElement;
    expect(aide.open).toBe(false);
  });
});

describe("Markdown", () => {
  const RAPPORT = [
    "# Rapport de mesure",
    "",
    "Mesuré sur des **cas fictifs**, avec `pytest`.",
    "",
    "## Résultats",
    "",
    "| Critère | Valeur |",
    "|---|---:|",
    "| Précision | 0,92 |",
    "| Rappel | 0,88 |",
    "",
    "- premier point",
    "- second point",
    "",
    "1. étape un",
    "2. étape deux",
    "",
    "```",
    "python -m pytest",
    "```",
    "",
    "<script>alert(1)</script>",
    "[source](javascript:alert(1)) et [doc](https://exemple.test/doc)",
  ].join("\n");

  it("rend titres, tableau, listes, gras et code", () => {
    const { container } = render(<Markdown texte={RAPPORT} niveauTitre={3} />);
    expect(screen.getByRole("heading", { level: 3, name: "Rapport de mesure" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 4, name: "Résultats" })).toBeTruthy();
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(["Critère", "Valeur"]);
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(screen.getByText("cas fictifs").tagName).toBe("STRONG");
    expect(screen.getByText("pytest").tagName).toBe("CODE");
    expect(container.querySelectorAll("ul > li")).toHaveLength(2);
    expect(container.querySelectorAll("ol > li")).toHaveLength(2);
    expect(container.querySelector("pre")?.textContent).toBe("python -m pytest");
  });

  it("n'exécute rien : le HTML reste du texte, seuls les liens http(s) sont des liens", () => {
    const { container } = render(<Markdown texte={RAPPORT} />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("<script>alert(1)</script>");
    expect(screen.queryByRole("link", { name: "source" })).toBeNull();
    expect(screen.getByRole("link", { name: "doc" }).getAttribute("href")).toBe("https://exemple.test/doc");
  });
});
