// Page « Tableau de bord » : indicateurs, évolution du score et risque par type d'attaque.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { SESSION, TROUVAILLES, historiqueSimulation, risque } from "./fixtures";
import { TableauDeBord } from "./TableauDeBord";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);

function donnees() {
  m.risque.mockResolvedValue(risque());
  m.trouvailles.mockResolvedValue(TROUVAILLES);
  m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
}

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
});
afterEach(cleanup);

describe("TableauDeBord", () => {
  it("chargement", () => {
    m.risque.mockReturnValue(new Promise(() => {}));
    m.trouvailles.mockReturnValue(new Promise(() => {}));
    m.historiqueSimulation.mockReturnValue(new Promise(() => {}));
    render(<TableauDeBord />);
    expect(screen.getByRole("status").textContent).toMatch(/chargement/i);
    expect(screen.getByRole("heading", { level: 1, name: "Tableau de bord" })).toBeTruthy();
  });

  it("analyse non lancée : lien vers l'étape à faire", async () => {
    m.risque.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    m.trouvailles.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    render(<TableauDeBord />);
    expect((await screen.findByRole("link", { name: "Analyser mes résultats" })).getAttribute("href"))
      .toBe("/espace/donnees");
  });

  it("erreur puis « Réessayer »", async () => {
    m.risque.mockRejectedValueOnce(new api.ErreurApi("HTTP_500", "Erreur du serveur.", 500));
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    render(<TableauDeBord />);
    expect((await screen.findByRole("alert")).textContent).toContain("Erreur du serveur.");
    m.risque.mockResolvedValue(risque());
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByText("Score d'exposition")).toBeTruthy();
  });

  it("vide : aucune trouvaille", async () => {
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue([]);
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    render(<TableauDeBord />);
    expect(await screen.findByText("Rien n'a été trouvé à votre sujet")).toBeTruthy();
  });

  it("indicateurs tirés des vraies réponses", async () => {
    donnees();
    render(<TableauDeBord />);
    const score = (await screen.findByText("Score d'exposition")).closest("section") as HTMLElement;
    expect(within(score).getByText("58")).toBeTruthy();
    expect(within(score).getByText("Élevé")).toBeTruthy();
    const trouvees = screen.getByText("Données trouvées").closest("section") as HTMLElement;
    expect(within(trouvees).getByText("3")).toBeTruthy();
    expect(within(trouvees).getByText("dont 2 confirmées")).toBeTruthy();
    const actions = screen.getByText("Actions restantes").closest("section") as HTMLElement;
    expect(within(actions).getByText("2")).toBeTruthy();
    const simulations = screen.getByText("Simulations repérées").closest("section") as HTMLElement;
    expect(within(simulations).getByText("1 / 2")).toBeTruthy();
    expect(within(simulations).getByText("niveau actuel : 2")).toBeTruthy();
  });

  it("évolution du score et risque par type d'attaque", async () => {
    donnees();
    render(<TableauDeBord />);
    const courbe = await screen.findByRole("img", { name: /Évolution du score/ });
    expect(courbe.getAttribute("aria-label")).toContain("66");
    expect(courbe.getAttribute("aria-label")).toContain("58");
    const types = screen.getByRole("region", { name: "Risque par type d'attaque" });
    expect(within(types).getAllByRole("meter").map((b) => b.getAttribute("aria-label")))
      .toEqual(["Hameçonnage ciblé", "Fraude financière", "Atteinte à la réputation"]);
  });

  it("un seul point d'historique : état vide explicite pour la courbe", async () => {
    m.risque.mockResolvedValue(risque({ historique: [{ date: "2026-12-01T09:00:00+00:00", score: 58, niveau: "high" }] }));
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation({ resultats: [] }));
    render(<TableauDeBord />);
    expect(await screen.findByText(/Pas encore d'évolution/)).toBeTruthy();
    expect(screen.queryByRole("img", { name: /Évolution du score/ })).toBeNull();
    const simulations = screen.getByText("Simulations repérées").closest("section") as HTMLElement;
    expect(within(simulations).getByText("Aucune")).toBeTruthy();
  });

  it("l'historique des simulations en échec n'empêche pas la page", async () => {
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.historiqueSimulation.mockRejectedValue(new api.ErreurApi("RESEAU", "x", 0));
    render(<TableauDeBord />);
    const simulations = (await screen.findByText("Simulations repérées")).closest("section") as HTMLElement;
    expect(within(simulations).getByText("Indisponible")).toBeTruthy();
  });
});
