// Page « Mon risque » : jauge, risque par type d'attaque et ce qui pèse le plus.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { SESSION, TROUVAILLES, evaluation, risque } from "./fixtures";
import { Risque } from "./Risque";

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
});
afterEach(cleanup);

describe("Risque", () => {
  it("chargement", () => {
    m.risque.mockReturnValue(new Promise(() => {}));
    render(<Risque />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Mon risque" })).toBeTruthy();
  });

  it("analyse en cours : lien pour la suivre", async () => {
    m.risque.mockRejectedValue(new api.ErreurApi("ANALYSE_EN_COURS", "x", 409));
    render(<Risque />);
    expect(await screen.findByRole("link", { name: "Suivre l'analyse" })).toBeTruthy();
  });

  it("erreur puis « Réessayer »", async () => {
    m.risque.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Risque />);
    await screen.findByRole("alert");
    m.risque.mockResolvedValue(risque());
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("meter", { name: "Score global" })).toBeTruthy();
  });

  it("vide : aucune donnée confirmée dans le score", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ statut: "vide", score: 0, niveau: "low",
      scenarios: [], contributions: [], actions: [] }) }));
    render(<Risque />);
    expect(await screen.findByText("Aucune donnée ne compte encore dans votre score")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Confirmer mes données" })).toBeTruthy();
  });

  it("score global, niveaux et types d'attaque", async () => {
    m.risque.mockResolvedValue(risque());
    render(<Risque />);
    const jauge = await screen.findByRole("meter", { name: "Score global" });
    expect(jauge.getAttribute("aria-valuetext")).toBe("58 sur 100, élevé");
    expect(screen.getByText(/0–24 faible/)).toBeTruthy();
    const types = screen.getByRole("region", { name: "Par type d'attaque" });
    expect(within(types).getAllByRole("meter")).toHaveLength(3);
  });

  it("ce qui pèse le plus : points regroupés par trouvaille, triés, avec le domaine", async () => {
    m.risque.mockResolvedValue(risque());
    render(<Risque />);
    const region = await screen.findByRole("region", { name: "Ce qui pèse le plus dans votre score" });
    const barres = within(region).getAllByRole("meter");
    expect(barres.map((b) => b.getAttribute("aria-label"))).toEqual([
      "Mot de passe divulgué (base-fuites.test)", "Coordonnées (profils.test)",
    ]);
    // 40 points sur 60 pour t-2, 20 sur 60 pour t-1.
    expect(barres.map((b) => b.getAttribute("aria-valuetext"))).toEqual(["67 %", "33 %"]);
  });

  it("notes : score partiel, fraîcheur inconnue, trouvailles exclues", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ statut: "partiel", fraicheurInconnue: 2,
      trouvaillesExclues: 1, sansPersona: true }) }));
    render(<Risque />);
    const notes = await screen.findByRole("list", { name: "À savoir sur ce score" });
    expect(within(notes).getAllByRole("listitem")).toHaveLength(4);
  });
});
