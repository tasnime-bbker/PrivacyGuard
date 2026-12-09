// Tableau de bord : parcours en 4 étapes, étape en cours et bouton vers l'étape suivante,
// puis l'essentiel (score, à vérifier, 3 actions principales). Données inventées.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { SESSION, TROUVAILLES, action, evaluation, historiqueSimulation, risque, trouvaille } from "./fixtures";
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
  m.sessionCourante.mockReturnValue(SESSION);
  m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
});
afterEach(cleanup);

async function parcours() {
  const liste = await screen.findByRole("list", { name: "Votre parcours en 4 étapes" });
  const etapes = within(liste).getAllByRole("listitem");
  const courante = etapes.findIndex((e) => e.getAttribute("aria-current") === "step");
  return { etapes, courante };
}

describe("parcours", () => {
  it("analyse non lancée : étape 1, bouton « Analyser mes résultats »", async () => {
    m.risque.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    m.trouvailles.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    render(<TableauDeBord />);
    const { etapes, courante } = await parcours();
    expect(etapes.map((e) => e.querySelector("[data-titre]")?.textContent)).toEqual(
      ["Analyser", "Confirmer « c'est moi »", "Voir mon risque", "Agir"]);
    expect(courante).toBe(0);
    expect(screen.getByRole("link", { name: "Analyser mes résultats" }).getAttribute("href")).toBe("/espace/donnees");
    expect(screen.queryByText("Score d'exposition")).toBeNull();
  });

  it("des trouvailles à vérifier : étape 2", async () => {
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    render(<TableauDeBord />);
    const { etapes, courante } = await parcours();
    expect(courante).toBe(1);
    expect(etapes[0].textContent).toContain("terminée");
    expect(etapes[2].textContent).toContain("à venir");
    expect(screen.getByRole("link", { name: "Confirmer mes trouvailles" }).getAttribute("href")).toBe("/espace/donnees");
  });

  it("tout est vérifié, aucune action faite : étape 3", async () => {
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue(TOUTES_CONFIRMEES);
    render(<TableauDeBord />);
    expect((await parcours()).courante).toBe(2);
    expect(screen.getByRole("link", { name: "Voir mon risque" }).getAttribute("href")).toBe("/espace/risque");
  });

  it("une action déjà faite : étape 4", async () => {
    m.risque.mockResolvedValue(risque({ actionsFaites: [action(3)] }));
    m.trouvailles.mockResolvedValue(TOUTES_CONFIRMEES);
    render(<TableauDeBord />);
    expect((await parcours()).courante).toBe(3);
    expect(screen.getByRole("link", { name: "Continuer mon plan d'action" }).getAttribute("href")).toBe("/espace/actions");
  });

  it("plus rien à vérifier ni à faire : parcours terminé", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ actions: [] }), actionsFaites: [action(1)] }));
    m.trouvailles.mockResolvedValue(TOUTES_CONFIRMEES);
    render(<TableauDeBord />);
    const { etapes, courante } = await parcours();
    expect(courante).toBe(-1);
    expect(etapes.every((e) => e.textContent?.includes("terminée"))).toBe(true);
    expect(screen.getByText(/Parcours terminé/)).toBeTruthy();
  });
});

describe("l'essentiel après l'analyse", () => {
  it("nombre de trouvailles à vérifier", async () => {
    m.risque.mockResolvedValue(risque());
    m.trouvailles.mockResolvedValue([...TROUVAILLES, trouvaille("t-4", { statut: "new" })]);
    render(<TableauDeBord />);
    const bloc = (await screen.findByText("À vérifier")).closest("section") as HTMLElement;
    expect(within(bloc).getByText("2")).toBeTruthy();
  });

  it("3 actions principales, dans l'ordre du plan", async () => {
    m.risque.mockResolvedValue(risque({ evaluation: evaluation({ actions: [
      action(2, { code: "demander_dereferencement", gain: 5 }),
      action(4, { code: "supprimer_compte", gain: 2 }),
      action(1, { gain: 12 }),
      action(3, { code: "demander_effacement", gain: 3 }),
    ] }) }));
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    render(<TableauDeBord />);
    const carte = await screen.findByRole("region", { name: "Mes 3 actions principales" });
    expect(within(carte).getAllByRole("listitem").map((li) => li.querySelector("b")?.textContent)).toEqual(
      ["Changer le mot de passe", "Demander le déréférencement", "Demander l'effacement"]);
    expect(within(carte).getByText("−12 pts")).toBeTruthy();
    expect(within(carte).getByRole("link", { name: "Voir tout le plan d'action" }).getAttribute("href"))
      .toBe("/espace/actions");
  });
});
