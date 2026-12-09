// Composants de base de l'espace d'analyse : badge, jauge, barre, carte, jetons masqués.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Badge, BadgeNiveau } from "./Badge";
import { Barre } from "./Barre";
import { Carte } from "./Carte";
import { Jauge, niveauDuScore } from "./Jauge";
import { Jeton, TexteMasque } from "./Jeton";

afterEach(cleanup);

describe("Badge", () => {
  it("affiche son texte avec son ton", () => {
    render(<Badge ton="high">Élevée</Badge>);
    const badge = screen.getByText("Élevée");
    expect(badge.getAttribute("data-ton")).toBe("high");
  });

  it.each([
    ["low", "Faible"],
    ["medium", "Moyen"],
    ["high", "Élevé"],
    ["critical", "Critique"],
  ] as const)("donne le libellé français du niveau %s", (niveau, libelle) => {
    render(<BadgeNiveau niveau={niveau} />);
    expect(screen.getByText(libelle).getAttribute("data-ton")).toBe(niveau);
  });
});

describe("Jauge", () => {
  it.each([
    [0, "low"], [24, "low"], [25, "medium"], [49, "medium"], [50, "high"], [74, "high"], [75, "critical"], [100, "critical"],
  ] as const)("score %i → niveau %s (mêmes seuils que le backend)", (score, niveau) => {
    expect(niveauDuScore(score)).toBe(niveau);
  });

  it("expose sa valeur aux lecteurs d'écran", () => {
    render(<Jauge score={63} libelle="Score d'exposition" />);
    const jauge = screen.getByRole("meter", { name: "Score d'exposition" });
    expect(jauge.getAttribute("aria-valuenow")).toBe("63");
    expect(jauge.getAttribute("aria-valuemin")).toBe("0");
    expect(jauge.getAttribute("aria-valuemax")).toBe("100");
    expect(jauge.getAttribute("aria-valuetext")).toBe("63 sur 100, élevé");
    expect(screen.getByText("63")).toBeTruthy();
    expect(screen.getByText("Élevé")).toBeTruthy();
  });

  it("borne un score hors limites", () => {
    render(<Jauge score={140} libelle="Score" />);
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("100");
  });
});

describe("Barre", () => {
  it("expose libellé et valeur", () => {
    render(<Barre libelle="Usurpation" valeur={42} />);
    const barre = screen.getByRole("meter", { name: "Usurpation" });
    expect(barre.getAttribute("aria-valuenow")).toBe("42");
    expect(screen.getByText("42")).toBeTruthy();
  });

  it("accepte un maximum et un affichage personnalisés", () => {
    render(<Barre libelle="Probabilité" valeur={0.72} max={1} affichage="72 %" />);
    const barre = screen.getByRole("meter", { name: "Probabilité" });
    expect(barre.getAttribute("aria-valuemax")).toBe("1");
    expect(barre.getAttribute("aria-valuetext")).toBe("72 %");
    expect(screen.getByText("72 %")).toBeTruthy();
  });
});

describe("Carte", () => {
  it("est une région nommée par son titre", () => {
    render(<Carte titre="Risque par type d'attaque" note="5 scénarios"><p>contenu</p></Carte>);
    expect(screen.getByRole("region", { name: "Risque par type d'attaque" })).toBeTruthy();
    expect(screen.getByText("5 scénarios")).toBeTruthy();
    expect(screen.getByText("contenu")).toBeTruthy();
  });
});

describe("Jetons masqués", () => {
  it("décrit un jeton de l'utilisateur", () => {
    render(<Jeton valeur="<USER_EMAIL>" />);
    expect(screen.getByText("Votre e-mail (masqué)").getAttribute("data-jeton")).toBe("<USER_EMAIL>");
  });

  it("décrit un jeton de tiers", () => {
    render(<Jeton valeur="<OTHER_PERSON_2>" />);
    expect(screen.getByText("Nom d'une autre personne n°2 (masqué)").getAttribute("data-jeton")).toBe("<OTHER_PERSON_2>");
  });

  it("découpe un extrait masqué en texte et jetons", () => {
    const { container } = render(<TexteMasque texte="Écrire à <USER_EMAIL> ou <USER_EMAIL_2>, voir <OTHER_PHONE_1>." />);
    expect(container.textContent).toBe(
      "Écrire à Votre e-mail (masqué) ou Votre e-mail (masqué), voir Téléphone d'une autre personne n°1 (masqué).");
    expect(screen.getAllByText("Votre e-mail (masqué)").map((j) => j.getAttribute("data-jeton")))
      .toEqual(["<USER_EMAIL>", "<USER_EMAIL_2>"]);
    expect(screen.getByText("Téléphone d'une autre personne n°1 (masqué)").getAttribute("data-jeton")).toBe("<OTHER_PHONE_1>");
    expect(container.querySelectorAll("[data-jeton]")).toHaveLength(3);
  });

  it("laisse un texte sans jeton tel quel", () => {
    const { container } = render(<TexteMasque texte="Aucun jeton ici." />);
    expect(container.textContent).toBe("Aucun jeton ici.");
    expect(container.querySelectorAll("[data-jeton]")).toHaveLength(0);
  });
});
