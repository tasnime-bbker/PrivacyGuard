// Page « Ce qu'un escroc sait de vous » : fiche masquée, carte des liens et scénarios.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { FICHE, SESSION } from "./fixtures";
import { Escroc } from "./Escroc";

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

describe("Escroc", () => {
  it("chargement", () => {
    m.fiche.mockReturnValue(new Promise(() => {}));
    render(<Escroc />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Ce qu'un escroc sait de vous" })).toBeTruthy();
  });

  it("aucune confirmation : lien pour confirmer ses données", async () => {
    m.fiche.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "x", 409));
    render(<Escroc />);
    expect((await screen.findByRole("link", { name: "Confirmer mes données" })).getAttribute("href"))
      .toBe("/espace/donnees");
  });

  it("erreur puis « Réessayer »", async () => {
    m.fiche.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Escroc />);
    await screen.findByRole("alert");
    m.fiche.mockResolvedValue(FICHE);
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("region", { name: "Votre fiche (vue masquée)" })).toBeTruthy();
  });

  it("vide : fiche sans aucun élément", async () => {
    m.fiche.mockResolvedValue({ ...FICHE, jetons: [], attributsSansJeton: [], centresInteret: [], services: [],
      relations: [], scenarios: [], graphe: { noeuds: [FICHE.graphe.noeuds[0]], aretes: [] } });
    render(<Escroc />);
    expect(await screen.findByText("Votre fiche est vide")).toBeTruthy();
  });

  it("fiche masquée : jetons, informations déduites, intérêts, services, relations", async () => {
    m.fiche.mockResolvedValue(FICHE);
    render(<Escroc />);
    const carte = await screen.findByRole("region", { name: "Votre fiche (vue masquée)" });
    const c = within(carte);
    expect(c.getByText("Votre e-mail (masqué)").getAttribute("data-jeton")).toBe("<USER_EMAIL>");
    for (const texte of ["Ville", "Employeur", "Sport", "Cuisine", "Réseau social", "Commerce en ligne"]) {
      expect(c.getByText(texte)).toBeTruthy();
    }
    expect(c.getByText(/Personnes citées/).textContent).toContain("3 mentions dans 2 trouvailles");
    expect(c.getByText(/2 trouvailles écartées/)).toBeTruthy();
  });

  it("carte des liens : une image décrite, et la liste des liens en texte", async () => {
    m.fiche.mockResolvedValue(FICHE);
    render(<Escroc />);
    const carte = await screen.findByRole("region", { name: "Carte des liens" });
    expect(within(carte).getByRole("img", { name: /Vous, relié à 3 éléments/ })).toBeTruthy();
    const liste = within(carte).getByRole("list", { name: "Liens de la carte" });
    expect(within(liste).getByText("E-mail — trouvé sur profils.test")).toBeTruthy();
    expect(within(liste).getByText("Centre d'intérêt : Sport")).toBeTruthy();
    expect(within(liste).getByText("Personnes citées")).toBeTruthy();
  });

  it("scénarios : un bouton par scénario, détail au clic", async () => {
    m.fiche.mockResolvedValue(FICHE);
    render(<Escroc />);
    const bouton = await screen.findByRole("button", { name: /Vous envoyer un message piégé crédible/ });
    expect(bouton.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(bouton);
    expect(bouton.getAttribute("aria-expanded")).toBe("true");
    const detail = screen.getByText("Un message piégé peut citer votre employeur.").closest("div") as HTMLElement;
    expect(within(detail).getByText(/E-mail, Employeur/)).toBeTruthy();
    expect(within(detail).getByText("Comment vous protéger :")).toBeTruthy();
  });
});
