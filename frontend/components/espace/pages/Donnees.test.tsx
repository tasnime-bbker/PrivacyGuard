// Page « Mes données exposées » : lancement et suivi de l'analyse, puis trouvailles à confirmer.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { ETAT_TERMINE, SESSION, TROUVAILLES, trouvaille } from "./fixtures";
import { Donnees } from "./Donnees";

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
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("Donnees", () => {
  it("chargement", () => {
    m.etatAnalyse.mockReturnValue(new Promise(() => {}));
    render(<Donnees />);
    expect(screen.getByRole("status").textContent).toMatch(/chargement/i);
  });

  it("sans session : lien vers la vérification", async () => {
    m.sessionCourante.mockImplementation(() => { throw new api.ErreurApi("SESSION_ABSENTE", "x", 0); });
    render(<Donnees />);
    expect((await screen.findByRole("link", { name: "Lancer une vérification" })).getAttribute("href")).toBe("/check");
  });

  it("erreur puis « Réessayer »", async () => {
    m.etatAnalyse.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Donnees />);
    expect((await screen.findByRole("alert")).textContent).toContain("Le serveur ne répond pas.");
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("table")).toBeTruthy();
  });

  it("analyse non lancée : bouton qui la lance", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, etat: "non_lancee", classement: null, trouvailles: 0,
      faits: 0, total: 0 });
    m.lancerAnalyse.mockReturnValue(new Promise(() => {}));
    render(<Donnees />);
    fireEvent.click(await screen.findByRole("button", { name: "Analyser mes résultats" }));
    expect(m.lancerAnalyse).toHaveBeenCalledWith(SESSION);
  });

  it("collecte en cours au lancement : lien pour la suivre", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, etat: "non_lancee", classement: null });
    m.lancerAnalyse.mockRejectedValue(new api.ErreurApi("COLLECTE_EN_COURS", "x", 409));
    render(<Donnees />);
    fireEvent.click(await screen.findByRole("button", { name: "Analyser mes résultats" }));
    expect((await screen.findByRole("link", { name: "Suivre la collecte" })).getAttribute("href")).toBe("/results");
  });

  it("analyse en cours : progression, puis trouvailles quand elle se termine", async () => {
    vi.useFakeTimers();
    m.etatAnalyse
      .mockResolvedValueOnce({ ...ETAT_TERMINE, etat: "en_cours", classement: null, faits: 1, total: 4 })
      .mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    render(<Donnees />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    const progression = screen.getByRole("progressbar", { name: "Avancement de l'analyse" });
    expect(progression.getAttribute("aria-valuenow")).toBe("1");
    expect(progression.getAttribute("aria-valuemax")).toBe("4");
    await act(async () => { await vi.advanceTimersByTimeAsync(2500); });
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByRole("table")).toBeTruthy();
  });

  it("analyse échouée : explication et bouton pour la relancer", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, etat: "echouee", erreur: "ANALYSE_ECHOUEE", classement: null });
    render(<Donnees />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/a échoué/);
    expect(screen.getByRole("button", { name: "Relancer l'analyse" })).toBeTruthy();
  });

  it("vide : aucune trouvaille", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, trouvailles: 0 });
    m.trouvailles.mockResolvedValue([]);
    render(<Donnees />);
    expect(await screen.findByText("Aucune information trouvée")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("données : une ligne par trouvaille, extrait masqué et libellés français", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    render(<Donnees />);
    const table = await screen.findByRole("table");
    const lignes = within(table).getAllByRole("row").slice(1);
    expect(lignes).toHaveLength(3);
    expect(screen.getByText("3 éléments")).toBeTruthy();
    const deuxieme = within(lignes[2]); // les trouvailles à vérifier passent en tête
    expect(deuxieme.getByText("base-fuites.test")).toBeTruthy();
    expect(deuxieme.getByText("Mot de passe divulgué")).toBeTruthy();
    expect(deuxieme.getByText("Critique")).toBeTruthy();
    expect(deuxieme.getByText("Votre e-mail (masqué)").getAttribute("data-jeton")).toBe("<USER_EMAIL>");
    expect(deuxieme.getByRole("meter").getAttribute("aria-valuetext")).toBe("97 %");
  });

  it("classement dégradé : bandeau d'information", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, classement: "degrade" });
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    render(<Donnees />);
    expect((await screen.findByText(/Classement dégradé/)).closest("[role=note]")).toBeTruthy();
  });

  it("« C'est moi » confirme la trouvaille et met la ligne à jour", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.decider.mockResolvedValue(trouvaille("t-3", { domaine: "forum.test", categorie: "old_account", statut: "confirmed" }));
    render(<Donnees />);
    const ligne = (await screen.findByText("forum.test")).closest("tr") as HTMLElement;
    expect(within(ligne).getByText("À vérifier")).toBeTruthy();
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: "C'est moi" })); });
    expect(m.decider).toHaveBeenCalledWith(SESSION, "t-3", "moi");
    expect(within(ligne).getByText("Confirmée")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/score sera recalculé/);
  });

  it("une décision refusée est signalée sans perdre le tableau", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.decider.mockRejectedValue(new api.ErreurApi("TROUVAILLE_INCONNUE", "Trouvaille introuvable.", 404));
    render(<Donnees />);
    const ligne = (await screen.findByText("forum.test")).closest("tr") as HTMLElement;
    await act(async () => { fireEvent.click(within(ligne).getByRole("button", { name: "Pas moi" })); });
    expect(screen.getByRole("alert").textContent).toContain("Trouvaille introuvable.");
    expect(screen.getByRole("table")).toBeTruthy();
  });
});
