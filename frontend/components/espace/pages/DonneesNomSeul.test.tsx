// Page « Mes données exposées » : trouvailles « nom seul » et explication d'une analyse vide.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import type { Bilan } from "../../../src/api/analyseTypes";
import { ETAT_TERMINE, SESSION, TROUVAILLES, trouvaille } from "./fixtures";
import { Donnees } from "./Donnees";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);
const MESSAGE = "Seul le nom correspond : ce peut être un homonyme. Est-ce vous ?";
const NOM_SEUL = trouvaille("t-9", { domaine: "club.test", statut: "to_review", probabilite: 0,
  extrait: "<USER_PERSON> a rejoint le club.", nomSeul: true });

function bilan(autres: Partial<Bilan> = {}): Bilan {
  return { captures: 0, vides: 0, ecarteesIdentite: 0, sansDonneeUtilisateur: 0, bloquees: 0,
    classees: 0, replis: 0, nomSeul: 0, ...autres };
}

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
});
afterEach(cleanup);

describe("Donnees · nom seul", () => {
  it("affiche le message sur la trouvaille nom seul uniquement", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, trouvailles: 4 });
    m.trouvailles.mockResolvedValue([...TROUVAILLES, NOM_SEUL]);
    render(<Donnees />);
    const ligne = (await screen.findByText("club.test")).closest("tr") as HTMLElement;
    expect(within(ligne).getByText(MESSAGE)).toBeTruthy();
    expect(screen.getAllByText(MESSAGE)).toHaveLength(1);
  });

  it("« C'est moi » : confirmée, le message disparaît", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue([NOM_SEUL]);
    m.decider.mockResolvedValue({ ...NOM_SEUL, statut: "confirmed", probabilite: 0.85 });
    render(<Donnees />);
    const ligne = (await screen.findByText("club.test")).closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: "C'est moi" })); });
    expect(m.decider).toHaveBeenCalledWith(SESSION, "t-9", "moi");
    expect(within(ligne).getByText("Confirmée")).toBeTruthy();
    expect(screen.queryByText(MESSAGE)).toBeNull();
  });

  it("« Pas moi » : la trouvaille nom seul disparaît de la liste", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue([...TROUVAILLES, NOM_SEUL]);
    m.decider.mockResolvedValue({ ...NOM_SEUL, statut: "rejected" });
    render(<Donnees />);
    const ligne = (await screen.findByText("club.test")).closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: "Pas moi" })); });
    expect(m.decider).toHaveBeenCalledWith(SESSION, "t-9", "pas_moi");
    expect(screen.queryByText("club.test")).toBeNull();
    expect(screen.getByText("3 éléments")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/retirée/);
  });

  it("une trouvaille nom seul déjà refusée n'est pas montrée", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue([...TROUVAILLES, { ...NOM_SEUL, statut: "rejected" }]);
    render(<Donnees />);
    await screen.findByRole("table");
    expect(screen.queryByText("club.test")).toBeNull();
  });
});

describe("Donnees · analyse sans trouvaille", () => {
  it("explique pourquoi à partir du bilan (comptes)", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, trouvailles: 0, faits: 10, total: 10,
      bilan: bilan({ captures: 10, vides: 1, ecarteesIdentite: 6, sansDonneeUtilisateur: 2, bloquees: 1 }) });
    m.trouvailles.mockResolvedValue([]);
    render(<Donnees />);
    expect(await screen.findByText("Aucune information trouvée")).toBeTruthy();
    const vide = screen.getByText(/Sur 10 résultats de la collecte/).closest("[data-etat=vide]") as HTMLElement;
    const raisons = within(vide).getAllByRole("listitem").map((li) => li.textContent);
    expect(raisons).toEqual([
      "6 écartés : ils ne mentionnent ni votre nom ni vos autres données.",
      "2 sans aucune de vos données une fois vérifiés.",
      "1 bloqué par sécurité : le masquage n'était pas complet, rien n'a été envoyé.",
      "1 sans texte à analyser.",
    ]);
  });

  it("collecte vide : le dit simplement", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, trouvailles: 0, faits: 0, total: 0, bilan: bilan() });
    m.trouvailles.mockResolvedValue([]);
    render(<Donnees />);
    const texte = await screen.findByText("La collecte n'a renvoyé aucun résultat à analyser.");
    expect(within(texte.closest("[data-etat=vide]") as HTMLElement).queryByRole("list")).toBeNull();
  });
});
