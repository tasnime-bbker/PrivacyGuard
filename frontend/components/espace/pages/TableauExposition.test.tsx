// Page « Tableau d'exposition » : le tableau en liège, construit avec les vraies réponses.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { FICHE, SESSION, TROUVAILLES, risque } from "./fixtures";
import { TableauExposition } from "./TableauExposition";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});
// `next/font/local` n'existe qu'à la construction par Next.
vi.mock("../liege/polices", () => ({ manuscrite: { variable: "police-manuscrite" }, machine: { variable: "police-machine" } }));

const m = vi.mocked(api);

function donnees() {
  m.trouvailles.mockResolvedValue(TROUVAILLES);
  m.fiche.mockResolvedValue(FICHE);
  m.risque.mockResolvedValue(risque());
}

async function tableau() {
  render(<TableauExposition />);
  return screen.findByRole("region", { name: "Tableau en liège" });
}

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
});
afterEach(cleanup);

describe("TableauExposition — états", () => {
  it("chargement", () => {
    m.trouvailles.mockReturnValue(new Promise(() => {}));
    m.fiche.mockReturnValue(new Promise(() => {}));
    m.risque.mockReturnValue(new Promise(() => {}));
    render(<TableauExposition />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Tableau d'exposition" })).toBeTruthy();
  });

  it("analyse non lancée : lien vers l'étape à faire", async () => {
    m.trouvailles.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    m.fiche.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    m.risque.mockRejectedValue(new api.ErreurApi("ANALYSE_NON_LANCEE", "x", 409));
    render(<TableauExposition />);
    expect(await screen.findByRole("link", { name: "Analyser mes résultats" })).toBeTruthy();
  });

  it("erreur puis « Réessayer »", async () => {
    m.trouvailles.mockRejectedValueOnce(new api.ErreurApi("RESEAU", "Le serveur ne répond pas.", 0));
    m.fiche.mockResolvedValue(FICHE);
    m.risque.mockResolvedValue(risque());
    render(<TableauExposition />);
    await screen.findByRole("alert");
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("region", { name: "Tableau en liège" })).toBeTruthy();
  });

  it("vide : rien à épingler", async () => {
    m.trouvailles.mockResolvedValue([]);
    m.fiche.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "x", 409));
    m.risque.mockResolvedValue(risque());
    render(<TableauExposition />);
    expect(await screen.findByText("Le tableau est vide")).toBeTruthy();
  });

  it("sans fiche (aucune confirmation) : les trouvailles sont quand même épinglées", async () => {
    m.trouvailles.mockResolvedValue(TROUVAILLES);
    m.fiche.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "x", 409));
    m.risque.mockResolvedValue(risque());
    const liege = await tableau();
    expect(within(liege).getByRole("heading", { name: /Coordonnées/ })).toBeTruthy();
    expect(within(liege).queryByRole("heading", { name: /Scénarios d'attaque/ })).toBeNull();
  });
});

describe("TableauExposition — données", () => {
  it("dossiers par famille, polaroïd avec le score, polices déclarées", async () => {
    donnees();
    const liege = await tableau();
    const titres = within(liege).getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(titres).toEqual(expect.arrayContaining([
      expect.stringContaining("Coordonnées"), expect.stringContaining("Mot de passe divulgué"),
      expect.stringContaining("Scénarios d'attaque"), expect.stringContaining("Relations visibles"),
      expect.stringContaining("Comment c'est trouvé"),
    ]));
    expect(within(liege).getByText("58 · élevé")).toBeTruthy();
    const racine = liege.closest("[data-liege]") as HTMLElement;
    expect(racine.className).toContain("police-manuscrite");
    expect(racine.className).toContain("police-machine");
  });

  it("« Relations visibles » : comptes seulement, aucun nom ni jeton", async () => {
    donnees();
    const liege = await tableau();
    const dossier = within(liege).getByRole("heading", { name: /Relations visibles/ }).closest("section") as HTMLElement;
    expect(dossier.textContent).toContain("Personnes citées");
    expect(dossier.textContent).toContain("3 mentions");
    expect(dossier.textContent).toContain("2 trouvailles");
    expect(dossier.textContent).not.toMatch(/<(USER|OTHER)_/);
    expect(within(dossier).queryAllByRole("button")).toHaveLength(0);
  });

  it("une carte par trouvaille, ouverte au clavier, avec le détail et « Ce que vous pouvez faire »", async () => {
    donnees();
    const liege = await tableau();
    const carte = within(liege).getAllByRole("button", { name: "base-fuites.test" })[0];
    expect(carte.tagName).toBe("BUTTON");
    fireEvent.click(carte);
    const tiroir = screen.getByRole("complementary", { name: "Détail : base-fuites.test" });
    const t = within(tiroir);
    expect(t.getByText("Votre e-mail (masqué)").getAttribute("data-jeton")).toBe("<USER_EMAIL>");
    expect(t.getByText("Base de fuites")).toBeTruthy();
    expect(t.getByText("97 %")).toBeTruthy();
    expect(t.getByText("40 points")).toBeTruthy();
    expect(t.getByText("Ce que vous pouvez faire")).toBeTruthy();
    expect(t.getByText(/Changer le mot de passe/)).toBeTruthy();
    expect(t.getByRole("link", { name: "Ouvrir le plan d'action" }).getAttribute("href")).toBe("/espace/actions");
    expect(document.activeElement).toBe(t.getByRole("button", { name: "Fermer le détail" }));
  });

  it("Échap ferme le détail et rend le focus à la carte", async () => {
    donnees();
    const liege = await tableau();
    const carte = within(liege).getAllByRole("button", { name: "base-fuites.test" })[0];
    carte.focus();
    fireEvent.click(carte);
    fireEvent.keyDown(document.activeElement as Element, { key: "Escape" });
    expect(screen.queryByRole("complementary", { name: /Détail/ })).toBeNull();
    expect(document.activeElement).toBe(carte);
  });

  it("une trouvaille à vérifier renvoie vers la page de confirmation", async () => {
    donnees();
    const liege = await tableau();
    fireEvent.click(within(liege).getAllByRole("button", { name: "forum.test" })[0]);
    expect(screen.getByRole("link", { name: "Confirmer sur « Mes données exposées »" }).getAttribute("href"))
      .toBe("/espace/donnees");
  });

  it("scénario d'attaque : explication et conseil", async () => {
    donnees();
    const liege = await tableau();
    fireEvent.click(within(liege).getByRole("button", { name: "Se faire passer pour vous" }));
    const tiroir = within(screen.getByRole("complementary", { name: "Détail : Se faire passer pour vous" }));
    expect(tiroir.getByText("Un faux profil peut reprendre votre nom.")).toBeTruthy();
    expect(tiroir.getByText("Ce que vous pouvez faire")).toBeTruthy();
  });

  it("recherche : nombre de cartes trouvées, les autres estompées", async () => {
    donnees();
    const liege = await tableau();
    fireEvent.change(screen.getByRole("searchbox", { name: "Rechercher dans le tableau" }), { target: { value: "fuites" } });
    expect(screen.getByText("2 trouvé(s)")).toBeTruthy();
    const fuite = within(liege).getAllByRole("button", { name: "base-fuites.test" })[0];
    expect(fuite.closest("article")?.getAttribute("data-recherche")).toBe("trouve");
    const forum = within(liege).getAllByRole("button", { name: "forum.test" })[0];
    expect(forum.closest("article")?.getAttribute("data-recherche")).toBe("estompe");
  });

  it("filtre par gravité, puis à vérifier", async () => {
    donnees();
    const liege = await tableau();
    const filtre = screen.getByRole("button", { name: "Afficher : tout" });
    fireEvent.click(filtre);
    expect(filtre.textContent).toBe("Afficher : critique et élevée");
    const article = (nom: string) => within(liege).getAllByRole("button", { name: nom })[0].closest("article");
    expect(article("base-fuites.test")?.hasAttribute("data-estompe")).toBe(false);
    expect(article("profils.test")?.hasAttribute("data-estompe")).toBe(true);
    fireEvent.click(filtre);
    fireEvent.click(filtre);
    expect(filtre.textContent).toBe("Afficher : à vérifier");
    expect(article("forum.test")?.hasAttribute("data-estompe")).toBe(false);
  });

  it("relier deux cartes tire un fil ; « Effacer mes fils » les retire", async () => {
    donnees();
    const liege = await tableau();
    const relier = screen.getByRole("button", { name: "Relier des cartes" });
    fireEvent.click(relier);
    expect(relier.getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(within(liege).getAllByRole("button", { name: "base-fuites.test" })[0]);
    expect(screen.queryByRole("complementary", { name: /Détail/ })).toBeNull();
    fireEvent.click(within(liege).getByRole("button", { name: "Se faire passer pour vous" }));
    expect(liege.querySelectorAll("[data-fil]")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Effacer mes fils" }));
    expect(liege.querySelectorAll("[data-fil]")).toHaveLength(0);
  });

  it("post-it : ajouté au clavier, modifiable, arrachable", async () => {
    donnees();
    await tableau();
    fireEvent.click(screen.getByRole("button", { name: "Ajouter un post-it" }));
    const note = screen.getByRole("textbox", { name: "Post-it 1" });
    expect(document.activeElement).toBe(note);
    fireEvent.change(note, { target: { value: "À traiter en premier" } });
    fireEvent.click(screen.getByRole("button", { name: "Arracher le post-it 1" }));
    expect(screen.queryByRole("textbox", { name: "Post-it 1" })).toBeNull();
  });

  it("vue d'ensemble : totaux et accès direct aux dossiers", async () => {
    donnees();
    await tableau();
    fireEvent.click(screen.getByRole("button", { name: "Vue d'ensemble" }));
    const tiroir = within(screen.getByRole("complementary", { name: "Détail : Vue d'ensemble" }));
    expect(tiroir.getByText("Trouvailles épinglées").nextElementSibling?.textContent).toBe("3");
    expect(tiroir.getByText("Relations visibles (mentions)").nextElementSibling?.textContent).toBe("3");
    expect(tiroir.getByRole("button", { name: "Coordonnées" })).toBeTruthy();
  });

  it("zoom au clavier sur le liège, et boutons de zoom", async () => {
    donnees();
    const liege = await tableau();
    const plateau = liege.querySelector("[data-plateau]") as HTMLElement;
    const avant = plateau.style.transform;
    act(() => { fireEvent.click(screen.getByRole("button", { name: "Zoomer" })); });
    expect(plateau.style.transform).not.toBe(avant);
    const zoome = plateau.style.transform;
    fireEvent.keyDown(liege, { key: "ArrowRight" });
    expect(plateau.style.transform).not.toBe(zoome);
  });
});
