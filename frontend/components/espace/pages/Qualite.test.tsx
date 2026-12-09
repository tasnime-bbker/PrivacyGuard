// Page « Qualité et preuves » : rapports de mesure réels, critères et texte complet.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { RAPPORTS } from "./fixtures";
import { Qualite } from "./Qualite";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

describe("Qualite", () => {
  it("chargement", () => {
    m.evaluations.mockReturnValue(new Promise(() => {}));
    render(<Qualite />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Qualité et preuves" })).toBeTruthy();
  });

  it("erreur puis « Réessayer »", async () => {
    m.evaluations.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Qualite />);
    await screen.findByRole("alert");
    m.evaluations.mockResolvedValue(RAPPORTS);
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("region", { name: "Score de risque" })).toBeTruthy();
  });

  it("vide : aucun rapport de mesure publié", async () => {
    m.evaluations.mockResolvedValue([]);
    render(<Qualite />);
    expect(await screen.findByText("Aucune mesure publiée pour l'instant")).toBeTruthy();
  });

  it("un rapport par carte, critères avec valeur, objectif et état", async () => {
    m.evaluations.mockResolvedValue(RAPPORTS);
    render(<Qualite />);
    const risque = within(await screen.findByRole("region", { name: "Score de risque" }));
    const lignes = risque.getAllByRole("row").slice(1);
    expect(within(lignes[0]).getByText("Paires de cas cohérentes")).toBeTruthy();
    expect(within(lignes[0]).getByText("7")).toBeTruthy();
    expect(within(lignes[0]).getByText("≥ 8")).toBeTruthy();
    expect(within(lignes[0]).getByText("Non atteint")).toBeTruthy();
    expect(within(lignes[1]).getByText("100 %")).toBeTruthy();
    expect(within(lignes[1]).getByText("Atteint")).toBeTruthy();
    expect(risque.getByText(/30\/11\/2026/)).toBeTruthy();
    const fraude = within(screen.getByRole("region", { name: "Analyse de fraude" }));
    expect(fraude.getByText("Non mesuré")).toBeTruthy();
    expect(fraude.getByText("≥ 0,9")).toBeTruthy();
    expect(fraude.getByText("Pas encore mesuré")).toBeTruthy();
  });

  it("« Lire le rapport » affiche son texte", async () => {
    m.evaluations.mockResolvedValue(RAPPORTS);
    m.texteEvaluation.mockResolvedValue({ id: "risque", titre: "Score de risque", texte: "# Rapport\nCas fictifs." });
    render(<Qualite />);
    const carte = within(await screen.findByRole("region", { name: "Score de risque" }));
    const bouton = carte.getByRole("button", { name: "Lire le rapport" });
    await act(async () => { fireEvent.click(bouton); });
    expect(m.texteEvaluation).toHaveBeenCalledWith("risque");
    expect(bouton.getAttribute("aria-expanded")).toBe("true");
    expect(carte.getByText(/Cas fictifs\./)).toBeTruthy();
  });

  it("texte absent : message sans casser la carte", async () => {
    m.evaluations.mockResolvedValue(RAPPORTS);
    m.texteEvaluation.mockRejectedValue(new api.ErreurApi("RAPPORT_ABSENT", "Le texte de ce rapport n'est pas disponible.", 404));
    render(<Qualite />);
    const carte = within(await screen.findByRole("region", { name: "Score de risque" }));
    await act(async () => { fireEvent.click(carte.getByRole("button", { name: "Lire le rapport" })); });
    expect(carte.getByRole("alert").textContent).toContain("pas disponible");
  });
});
