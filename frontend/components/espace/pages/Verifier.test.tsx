// Page « Vérifier un message » : saisie, verdict, signaux et parcours « j'ai déjà cliqué ».
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { SESSION, VERDICT } from "./fixtures";
import { Verifier } from "./Verifier";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);
const TEXTE = "Message fictif : votre colis attend, payez ici http://colis.test";

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
});
afterEach(cleanup);

function saisir(texte = TEXTE) {
  fireEvent.change(screen.getByRole("textbox", { name: "Message à vérifier" }), { target: { value: texte } });
}

describe("Verifier", () => {
  it("vide au départ : aucun exemple prérempli, bouton inactif", () => {
    render(<Verifier />);
    expect(screen.getByRole("heading", { level: 1, name: "Vérifier un message" })).toBeTruthy();
    expect((screen.getByRole("textbox", { name: "Message à vérifier" }) as HTMLTextAreaElement).value).toBe("");
    expect(screen.getByRole("button", { name: "Analyser" })).toHaveProperty("disabled", true);
    expect(screen.getByText("Le résultat apparaîtra ici.")).toBeTruthy();
  });

  it("chargement pendant l'analyse", () => {
    m.analyserMessage.mockReturnValue(new Promise(() => {}));
    render(<Verifier />);
    saisir();
    fireEvent.click(screen.getByRole("button", { name: "Analyser" }));
    expect(screen.getByRole("status").textContent).toMatch(/Analyse/);
  });

  it("envoie le texte, la langue et la session", async () => {
    m.analyserMessage.mockResolvedValue(VERDICT);
    render(<Verifier />);
    saisir();
    fireEvent.change(screen.getByRole("combobox", { name: "Langue du message" }), { target: { value: "en" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Analyser" })); });
    expect(m.analyserMessage).toHaveBeenCalledWith({ texte: TEXTE, lang: "en", sessionId: SESSION });
  });

  it("sans session : l'analyse se fait quand même, sans lien avec les données", async () => {
    m.sessionCourante.mockImplementation(() => { throw new api.ErreurApi("SESSION_ABSENTE", "x", 0); });
    m.analyserMessage.mockResolvedValue({ ...VERDICT, exposition: [] });
    render(<Verifier />);
    saisir();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Analyser" })); });
    expect(m.analyserMessage).toHaveBeenCalledWith({ texte: TEXTE, lang: "fr" });
  });

  it("erreur puis « Réessayer »", async () => {
    m.analyserMessage.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Verifier />);
    saisir();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Analyser" })); });
    expect(screen.getByRole("alert").textContent).toContain("Le serveur ne répond pas.");
    m.analyserMessage.mockResolvedValue(VERDICT);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Réessayer" })); });
    expect(screen.getByRole("meter", { name: "Score du message" })).toBeTruthy();
  });

  it("masquage indisponible : explication sans « Réessayer »", async () => {
    m.analyserMessage.mockRejectedValue(new api.ErreurApi("MASQUAGE_INDISPONIBLE", "x", 503));
    render(<Verifier />);
    saisir();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Analyser" })); });
    expect(screen.getByRole("alert").textContent).toMatch(/masquage/);
    expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull();
  });

  it("verdict : score, conclusion, signaux, exposition et quoi faire", async () => {
    m.analyserMessage.mockResolvedValue(VERDICT);
    render(<Verifier />);
    saisir();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Analyser" })); });
    const verdict = within(screen.getByRole("region", { name: "Verdict" }));
    expect(verdict.getByRole("meter", { name: "Score du message" }).getAttribute("aria-valuenow")).toBe("70");
    expect(verdict.getByText("Probable arnaque")).toBeTruthy();
    const signaux = verdict.getByRole("list", { name: "Signaux repérés" });
    expect(within(signaux).getAllByRole("listitem")).toHaveLength(2);
    expect(within(signaux).getByText("Urgence pressante")).toBeTruthy();
    expect(within(signaux).getByText("+20")).toBeTruthy();
    expect(verdict.getByText(/Coordonnées/)).toBeTruthy();
    expect(verdict.getByText("Ne cliquez sur aucun lien")).toBeTruthy();
    const deja = verdict.getByText("J'ai déjà cliqué…").closest("details") as HTMLElement;
    expect(within(deja).getByText("Contactez votre banque")).toBeTruthy();
  });

  it("peu suspect et analyse du texte indisponible : le dit clairement", async () => {
    m.analyserMessage.mockResolvedValue({ ...VERDICT, score: 10, niveau: "low", signaux: [],
      statutLinguistique: "unavailable", exposition: [] });
    render(<Verifier />);
    saisir();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Analyser" })); });
    expect(screen.getByText("Peu suspect")).toBeTruthy();
    expect(screen.getByText("Aucun signal repéré.")).toBeTruthy();
    expect(screen.getByText(/analyse du texte n'était pas disponible/)).toBeTruthy();
  });
});
