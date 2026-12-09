// Page « Entraînement anti-arnaque » : mode aperçu, message simulé, débrief et historique.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { MESSAGE, SESSION, historiqueSimulation } from "./fixtures";
import { Entrainement } from "./Entrainement";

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

async function avecMessage() {
  m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
  m.messageSimulation.mockResolvedValue({ mode: "apercu", niveau: 2, message: MESSAGE });
  render(<Entrainement />);
  const bouton = await screen.findByRole("button", { name: "Recevoir un message d'entraînement" });
  await act(async () => { fireEvent.click(bouton); });
  return screen.getByRole("region", { name: /Boîte de réception simulée/ });
}

describe("Entrainement", () => {
  it("chargement", () => {
    m.historiqueSimulation.mockReturnValue(new Promise(() => {}));
    render(<Entrainement />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Entraînement anti-arnaque" })).toBeTruthy();
  });

  it("sans session : lien vers la vérification", async () => {
    m.sessionCourante.mockImplementation(() => { throw new api.ErreurApi("SESSION_ABSENTE", "x", 0); });
    render(<Entrainement />);
    expect(await screen.findByRole("link", { name: "Lancer une vérification" })).toBeTruthy();
  });

  it("erreur puis « Réessayer »", async () => {
    m.historiqueSimulation.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    render(<Entrainement />);
    await screen.findByRole("alert");
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("button", { name: "Recevoir un message d'entraînement" })).toBeTruthy();
  });

  it("aperçu seulement, niveau courant et place réservée à l'envoi", async () => {
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    render(<Entrainement />);
    expect(await screen.findByText("Aperçu – aucun message n'est envoyé")).toBeTruthy();
    const niveaux = screen.getByRole("list", { name: "Niveau de difficulté : 2 sur 5" });
    expect(within(niveaux).getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getByRole("region", { name: "Envoi et consentement" })).toBeTruthy();
    const resultats = screen.getByRole("region", { name: "Mes résultats" });
    expect(within(resultats).getByText("1 signalé")).toBeTruthy();
    expect(within(resultats).getByText("1 cliqué")).toBeTruthy();
    expect(within(resultats).getByText("0 ignoré")).toBeTruthy();
  });

  it("vide : aucun résultat encore", async () => {
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation({ resultats: [] }));
    render(<Entrainement />);
    expect(await screen.findByText("Aucun entraînement pour l'instant")).toBeTruthy();
  });

  it("âge non vérifié : explication, lien vers le compte, pas de message", async () => {
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation({ acces: { autorise: false, code: "AGE_NON_VERIFIE" } }));
    render(<Entrainement />);
    expect((await screen.findByRole("link", { name: "Ouvrir mon compte" })).getAttribute("href")).toBe("/account");
    expect(screen.queryByRole("button", { name: "Recevoir un message d'entraînement" })).toBeNull();
  });

  it("consentement absent : explication, pas de message", async () => {
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation({ acces: { autorise: false, code: "CONSENTEMENT_ABSENT" } }));
    render(<Entrainement />);
    expect(await screen.findByText(/accord/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Recevoir un message d'entraînement" })).toBeNull();
  });

  it("les informations autorisées sont envoyées, rien n'est coché par défaut", async () => {
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    m.messageSimulation.mockReturnValue(new Promise(() => {}));
    render(<Entrainement />);
    const email = await screen.findByRole("checkbox", { name: "E-mail" });
    expect((email as HTMLInputElement).checked).toBe(false);
    fireEvent.click(email);
    fireEvent.click(screen.getByRole("checkbox", { name: "Nom" }));
    fireEvent.click(screen.getByRole("button", { name: "Recevoir un message d'entraînement" }));
    expect(m.messageSimulation).toHaveBeenCalledWith(SESSION, "fr", ["nom", "email"]);
  });

  it("aucun scénario possible : message du serveur, sans casser la page", async () => {
    m.historiqueSimulation.mockResolvedValue(historiqueSimulation());
    m.messageSimulation.mockRejectedValue(new api.ErreurApi("AUCUN_SCENARIO", "Autorisez plus d'attributs.", 409));
    render(<Entrainement />);
    const bouton = await screen.findByRole("button", { name: "Recevoir un message d'entraînement" });
    await act(async () => { fireEvent.click(bouton); });
    expect(screen.getByRole("alert").textContent).toContain("Autorisez plus d'attributs.");
    expect(screen.getByRole("region", { name: "Mes résultats" })).toBeTruthy();
  });

  it("message : expéditeur, objet, bandeau, jetons et lien d'entraînement", async () => {
    const boite = await avecMessage();
    const b = within(boite);
    expect(b.getByText(/Livraisons Exemple/).textContent).toContain("suivi-colis.test");
    expect(b.getByText("Votre colis vous attend")).toBeTruthy();
    expect(b.getByText("[SIMULATION] Ceci est un exercice d'entraînement.")).toBeTruthy();
    expect(b.getByText("Votre nom (masqué)").getAttribute("data-jeton")).toBe("<USER_PERSON>");
    expect(b.queryByText(/lien_entrainement/)).toBeNull();
    expect(b.getByRole("button", { name: /lien du message/ })).toBeTruthy();
  });

  it("signaler : débrief, indices repérés surlignés, nouveau niveau", async () => {
    m.resultatSimulation.mockResolvedValue({ niveau: 3, debrief: {
      issue: "signale", source: "evenement",
      indices: [{ ...MESSAGE.indices[0], etat: "repere" }],
      recommandations: ["verifier_par_canal_officiel", "signaler_message"],
    } });
    const boite = await avecMessage();
    await act(async () => {
      fireEvent.click(within(boite).getByRole("button", { name: "Signaler comme arnaque" }));
    });
    expect(m.resultatSimulation).toHaveBeenCalledWith(SESSION, "sim-1", "signale");
    const debrief = screen.getByRole("region", { name: "Débrief" });
    const d = within(debrief);
    expect(d.getByText("Bien joué : vous avez repéré l'arnaque.")).toBeTruthy();
    expect(d.getByText(/Urgence/).textContent).toContain("repéré");
    expect(d.getByText("Vérifiez par un canal officiel")).toBeTruthy();
    expect(d.getByText(/Niveau : 2 → 3/)).toBeTruthy();
    const marque = within(boite).getByText("avant demain");
    expect(marque.tagName).toBe("MARK");
    expect(marque.getAttribute("data-etat")).toBe("repere");
    expect(within(boite).getByRole("button", { name: "Signaler comme arnaque" })).toHaveProperty("disabled", true);
  });

  it("cliquer sur le lien du message compte comme « cliqué »", async () => {
    m.resultatSimulation.mockResolvedValue({ niveau: 1, debrief: {
      issue: "clique", source: "evenement", indices: [{ ...MESSAGE.indices[0], etat: "manque" }],
      recommandations: ["changer_mot_de_passe"],
    } });
    const boite = await avecMessage();
    await act(async () => { fireEvent.click(within(boite).getByRole("button", { name: /lien du message/ })); });
    expect(m.resultatSimulation).toHaveBeenCalledWith(SESSION, "sim-1", "clique");
    expect(screen.getByText("Vous avez cliqué : c'était un piège.")).toBeTruthy();
  });
});
