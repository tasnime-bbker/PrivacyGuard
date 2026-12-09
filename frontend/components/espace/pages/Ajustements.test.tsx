// Ajustements après vérification visuelle : actions distinguables et chiffres à la française,
// étape « Voir mon risque » mémorisée, score visible pendant le tri, Qualité sur une colonne.
// Données inventées.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { marquerRisqueVu, risqueVu } from "../memoire";
import { Donnees } from "./Donnees";
import { ETAT_TERMINE, RAPPORTS, SESSION, TROUVAILLES, action, evaluation, historiqueSimulation, risque, trouvaille }
  from "./fixtures";
import { Qualite } from "./Qualite";
import { Risque } from "./Risque";
import { TableauDeBord } from "./TableauDeBord";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);
const TOUTES_CONFIRMEES = TROUVAILLES.map((t) => ({ ...t, statut: "confirmed" as const }));

beforeEach(() => {
  vi.resetAllMocks();
  window.sessionStorage.clear();
  m.sessionCourante.mockReturnValue(SESSION);
  m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Mes 3 actions principales", () => {
  it("site visé, gains à la française, actions identiques regroupées", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ actions: [
      action(1, { code: "demander_effacement", trouvailles: ["t-1"], gain: 6.5 }),
      action(2, { code: "demander_effacement", trouvailles: ["t-1"], gain: 3.25 }),
      action(3, { code: "demander_effacement", trouvailles: ["t-2"], gain: 6.725 }),
      action(4, { code: "changer_mot_de_passe", trouvailles: ["t-2"], gain: 1 }),
      action(5, { code: "supprimer_compte", trouvailles: ["t-3"], gain: 0.5 }),
    ] }) }));
    m.trouvailles.mockResolvedValue([...TROUVAILLES, trouvaille("t-9", { domaine: "site_non_classe" })]);
    render(<TableauDeBord />);
    const carte = await screen.findByRole("region", { name: "Mes 3 actions principales" });
    const items = within(carte).getAllByRole("listitem");
    expect(items.map((li) => li.textContent?.split("−")[0].trim())).toEqual([
      "Demander l'effacement — profils.test × 2",
      "Demander l'effacement — base-fuites.test",
      "Changer le mot de passe — base-fuites.test",
    ]);
    expect(within(items[0]).getByText("−9,75 pts")).toBeTruthy();
    expect(within(items[1]).getByText("−6,73 pts")).toBeTruthy();
  });

  it("un site non classé est nommé ; la première action en format français", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ actions: [
      action(1, { code: "demander_dereferencement", trouvailles: ["t-9"], gain: 2.5 }),
    ] }) }));
    m.trouvailles.mockResolvedValue([...TROUVAILLES, trouvaille("t-9", { domaine: "site_non_classe" })]);
    render(<TableauDeBord />);
    const carte = await screen.findByRole("region", { name: "Mes 3 actions principales" });
    expect(within(carte).getByRole("listitem").textContent).toContain("Demander le déréférencement — Site non identifié");
    expect(screen.getByText("la première : −2,5 pts")).toBeTruthy();
  });
});

describe("étape « Voir mon risque » mémorisée", () => {
  it("ouvrir la page Mon risque la marque comme vue pour la session", async () => {
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    expect(risqueVu(SESSION)).toBe(false);
    render(<Risque />);
    await screen.findAllByRole("meter");
    expect(risqueVu(SESSION)).toBe(true);
    expect(risqueVu("autre-session")).toBe(false);
  });

  it("risque déjà vu : l'étape « Agir » est en cours", async () => {
    marquerRisqueVu(SESSION);
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue(TOUTES_CONFIRMEES);
    render(<TableauDeBord />);
    const liste = await screen.findByRole("list", { name: "Votre parcours en 4 étapes" });
    const etapes = within(liste).getAllByRole("listitem");
    expect(etapes.findIndex((e) => e.getAttribute("aria-current") === "step")).toBe(3);
    expect(screen.getByRole("link", { name: "Continuer mon plan d'action" })).toBeTruthy();
  });

  it("stockage indisponible : la règle précédente s'applique, sans erreur", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("bloqué"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("bloqué"); });
    expect(() => marquerRisqueVu(SESSION)).not.toThrow();
    expect(risqueVu(SESSION)).toBe(false);
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue(TOUTES_CONFIRMEES);
    render(<TableauDeBord />);
    const liste = await screen.findByRole("list", { name: "Votre parcours en 4 étapes" });
    expect(within(liste).getAllByRole("listitem").findIndex((e) => e.getAttribute("aria-current") === "step")).toBe(2);
  });
});

describe("Mes données : le score pendant le tri", () => {
  it("score affiché en haut, avec un lien vers Mon risque", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.risque.mockResolvedValue(risque());
    render(<Donnees />);
    const bloc = await screen.findByRole("region", { name: "Votre score" });
    expect(within(bloc).getByText("Votre score : 58 / 100 (Élevé)")).toBeTruthy();
    expect(within(bloc).getByRole("link", { name: "Voir mon risque" }).getAttribute("href")).toBe("/espace/risque");
  });

  it("mis à jour après une décision ; tout vérifié : message principal", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.risque.mockResolvedValueOnce(risque())
      .mockResolvedValue(risque({ evaluation: evaluation({ score: 61, niveau: "high" }) }));
    m.decider.mockResolvedValue(trouvaille("t-3", { domaine: "forum.test", statut: "confirmed" }));
    render(<Donnees />);
    await screen.findByText("Votre score : 58 / 100 (Élevé)");
    const ligne = screen.getByText("forum.test").closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: "C'est moi" })); });
    expect(m.risque).toHaveBeenCalledTimes(2);
    const bloc = screen.getByRole("region", { name: "Tout est vérifié — voici votre risque" });
    expect(within(bloc).getByText("Votre score : 61 / 100 (Élevé)")).toBeTruthy();
    expect(within(bloc).getByRole("link", { name: "Voir mon risque" }).getAttribute("data-taille")).toBe("grand");
  });

  it("risque indisponible : pas de bloc, le tableau reste", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.risque.mockRejectedValue(new api.ErreurApi("RESEAU", "x", 0));
    render(<Donnees />);
    await screen.findByRole("table");
    expect(screen.queryByText(/Votre score :/)).toBeNull();
  });
});

describe("Qualité", () => {
  it("rapports sur une seule colonne, pleine largeur", async () => {
    m.evaluations.mockResolvedValue(RAPPORTS);
    render(<Qualite />);
    const carte = await screen.findByRole("region", { name: "Score de risque" });
    expect(carte.parentElement?.getAttribute("data-colonnes")).toBe("1");
  });
});
