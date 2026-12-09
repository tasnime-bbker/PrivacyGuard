// Page « Plan d'action » : actions triées, simulation de l'effet et action faite.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { SESSION, TROUVAILLES, action, evaluation, risque } from "./fixtures";
import { Actions } from "./Actions";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
  m.trouvailles.mockResolvedValue(TROUVAILLES);
  m.simuler.mockImplementation(async (_s, rangs) =>
    evaluation({ score: rangs.length === 2 ? 30 : 52, niveau: rangs.length === 2 ? "medium" : "low" }));
});
afterEach(cleanup);

describe("Actions", () => {
  it("chargement", () => {
    m.risque.mockReturnValue(new Promise(() => {}));
    render(<Actions />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Plan d'action" })).toBeTruthy();
  });

  it("sans session : lien vers la vérification", async () => {
    m.sessionCourante.mockImplementation(() => { throw new api.ErreurApi("SESSION_ABSENTE", "x", 0); });
    render(<Actions />);
    expect(await screen.findByRole("link", { name: "Lancer une vérification" })).toBeTruthy();
  });

  it("erreur puis « Réessayer »", async () => {
    m.risque.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Actions />);
    await screen.findByRole("alert");
    m.risque.mockResolvedValue(risque());
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("table")).toBeTruthy();
  });

  it("vide : aucune action à proposer", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ actions: [] }) }));
    render(<Actions />);
    expect(await screen.findByText("Aucune action à proposer")).toBeTruthy();
  });

  it("actions triées par rang, avec effort, gain et source", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ actions: [
      action(2, { code: "demander_dereferencement", trouvailles: ["t-1"], effort: "moyen", gain: 5 }), action(1),
    ] }) }));
    render(<Actions />);
    const lignes = within(await screen.findByRole("table")).getAllByRole("row").slice(1);
    expect(within(lignes[0]).getByText("Changer le mot de passe")).toBeTruthy();
    expect(within(lignes[0]).getByText("base-fuites.test")).toBeTruthy();
    expect(within(lignes[0]).getByText("Facile")).toBeTruthy();
    expect(within(lignes[0]).getByText("−12")).toBeTruthy();
    expect(within(lignes[1]).getByText("Demander le déréférencement")).toBeTruthy();
  });

  it("avant / après : score si tout est fait, calculé par le serveur", async () => {
    m.risque.mockResolvedValue(risque());
    render(<Actions />);
    const region = await screen.findByRole("region", { name: "Score avant / après" });
    expect(await within(region).findByRole("meter", { name: "Si tout est fait" })).toBeTruthy();
    expect(m.simuler).toHaveBeenCalledWith(SESSION, [1, 2]);
    expect(within(region).getByRole("meter", { name: "Aujourd'hui" }).getAttribute("aria-valuenow")).toBe("58");
    expect(within(region).getByRole("meter", { name: "Si tout est fait" }).getAttribute("aria-valuenow")).toBe("30");
  });

  it("« Simuler » annonce l'effet d'une action sans rien enregistrer", async () => {
    m.risque.mockResolvedValue(risque());
    render(<Actions />);
    const ligne = (await screen.findByText("Changer le mot de passe")).closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: /Simuler/ })); });
    expect(m.simuler).toHaveBeenCalledWith(SESSION, [1]);
    expect(m.actionFaite).not.toHaveBeenCalled();
    expect(screen.getByRole("status").textContent)
      .toBe("Simulation : « Changer le mot de passe » ferait passer le score de 58 à 52.");
  });

  it("« Fait » recalcule le score et marque l'action faite", async () => {
    m.risque.mockResolvedValue(risque());
    m.actionFaite.mockResolvedValue(risque({
      evaluation: evaluation({ score: 47, niveau: "medium", actions: [action(1, { code: "demander_dereferencement",
        trouvailles: ["t-1"], effort: "moyen", gain: 5 })] }),
      actionsFaites: [action(1)],
    }));
    render(<Actions />);
    const ligne = (await screen.findByText("Changer le mot de passe")).closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: /Fait/ })); });
    expect(m.actionFaite).toHaveBeenCalledWith(SESSION, 1);
    expect(screen.getByRole("status").textContent).toBe("Score recalculé : 47.");
    const faites = screen.getByRole("list", { name: "Actions faites" });
    expect(within(faites).getByText(/Changer le mot de passe/)).toBeTruthy();
  });

  it("une action refusée est signalée", async () => {
    m.risque.mockResolvedValue(risque());
    m.actionFaite.mockRejectedValue(new api.ErreurApi("ACTION_INCONNUE", "Action introuvable.", 404));
    render(<Actions />);
    const ligne = (await screen.findByText("Changer le mot de passe")).closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: /Fait/ })); });
    expect(screen.getByRole("alert").textContent).toContain("Action introuvable.");
  });
});
