// Une seule fiche sur « Ce qu'un escroc sait » : identifiants en clair et dédoublonnés,
// services avec leur origine, relations COMPTÉES (jamais nommées), carte des liens à côté.
// Données INVENTÉES uniquement (domaines .example / .test).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import type { Fiche, Origines, Relation } from "../../../src/api/analyseTypes";
import { FournisseurAffichage } from "../clair/Affichage";
import { Escroc } from "./Escroc";
import { FICHE, SESSION, trouvaille } from "./fixtures";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);
const NOMS = ["Lina Testeur", "Lina T.", "L. Testeur"];
const TIERS = ["Karim Exemple", "Ada Fictive"];

const LISTE = [
  trouvaille("t-1", { domaine: "annuaire.example", rubrique: "coordonnees", statut: "confirmed",
    extrait: "<USER_PERSON>, <USER_EMAIL>" }),
  trouvaille("t-2", { domaine: "club.example", rubrique: "agenda", statut: "confirmed", categorie: "other",
    extrait: "<USER_PERSON> et <OTHER_PERSON_1> au tournoi" }),
  trouvaille("t-3", { domaine: "inconnu.local", agent: "IDCrawl · Usernames", rubrique: "comptes", statut: "confirmed",
    categorie: "identity", extrait: "<USER_PERSON_2> <USER_HANDLE>" }),
];

function rel(plateforme: string, contexte: Relation["contexte"], personne: string): Relation {
  return { plateforme, contexte, personne };
}

const ORIGINES: Origines = {
  identifiants: [
    { type: "name", valeur: NOMS[0] }, { type: "email", valeur: "lina.testeur@exemple.test" },
    { type: "name", valeur: NOMS[1] }, { type: "handle", valeur: "lina_t" }, { type: "name", valeur: NOMS[2] },
  ],
  comptes: [],
  origines: {
    "t-1": { texte: `${NOMS[0]}, lina.testeur@exemple.test`, url: "https://annuaire.example/a", titre: "", identifiants: [0, 1] },
    "t-2": { texte: `${NOMS[0]} et ${TIERS[0]} au tournoi`, url: "https://club.example/b", titre: "", identifiants: [0] },
    "t-3": { texte: `${NOMS[1]} lina_t`, url: "https://pseudos.example/c", titre: "", identifiants: [2, 3] },
  },
  relations: [
    rel("LinkedIn", "commentaires", "k1"), rel("LinkedIn", "commentaires", "k1"), rel("LinkedIn", "commentaires", "k1"),
    rel("LinkedIn", "commentaires", "k2"), rel("club.example", "textes", "k3"), rel("forum.example", "mentions", "k4"),
    rel("forum.example", "mentions", "k2"),
  ],
};

const AVEC_SERVICES: Fiche = {
  ...FICHE,
  attributs: [{ type: "service_utilise", centreInteret: null, service: "reseau_social", trouvailles: ["t-3"],
    domaines: ["inconnu.local"], modes: ["search_api"], observeLe: "2026-12-01T09:00:00+00:00", confiance: 0.9 }],
};

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
  m.trouvailles.mockResolvedValue(LISTE);
  m.origines.mockResolvedValue(ORIGINES);
  m.fiche.mockResolvedValue(AVEC_SERVICES);
});
afterEach(cleanup);

async function carte() {
  render(<FournisseurAffichage><Escroc /></FournisseurAffichage>);
  return screen.findByRole("region", { name: "Votre fiche" });
}

describe("Fiche unique", () => {
  it("une seule fiche ; la carte des liens reste à côté", async () => {
    await carte();
    expect(screen.getAllByRole("region", { name: /fiche/i }).map((r) => r.getAttribute("aria-label")
      ?? r.querySelector("h2,h3")?.textContent)).toEqual(["Votre fiche"]);
    expect(screen.queryByText("Votre fiche (vue masquée)")).toBeNull();
    expect(screen.getByRole("region", { name: "Carte des liens" })).toBeTruthy();
  });

  it("identifiants en clair : chaque variante, ses sources et son nombre de trouvailles", async () => {
    const c = await carte();
    const noms = c.querySelector('[data-groupe="nom"]');
    expect(noms?.textContent).toContain(NOMS[0]);
    expect(noms?.textContent).toContain(NOMS[1]);
    expect(noms?.textContent).toContain("2 trouvailles");
    expect(noms?.textContent).toContain("annuaire.example");
    expect(noms?.textContent).toContain("IDCrawl · Usernames");
    expect(c.querySelector('[data-groupe="pseudo"]')?.textContent).toContain("lina_t");
  });

  it("« Afficher masqué » repasse les identifiants en jetons", async () => {
    const c = await carte();
    fireEvent.click(screen.getAllByRole("switch", { name: "Afficher masqué" })[0]);
    expect(c.textContent).not.toContain(NOMS[0]);
    expect(c.querySelectorAll("[data-jeton]").length).toBeGreaterThan(0);
  });

  it("services utilisés avec leur origine", async () => {
    const c = await carte();
    expect(c.querySelector('[data-groupe="services"]')?.textContent).toMatch(/Réseau social.*IDCrawl · Usernames/);
  });

  it("relations : personnes distinctes, par plateforme et contexte, récurrentes, explication", async () => {
    const c = await carte();
    const r = c.querySelector('[data-groupe="relations"]')?.textContent ?? "";
    expect(r).toContain("4 personnes distinctes");
    expect(r).toMatch(/LinkedIn.*commentaires sous vos publications.*2 personnes.*4 apparitions/);
    expect(r).toContain("2 reviennent plusieurs fois");
    expect(r).toContain("la plus fréquente apparaît 3 fois");
    expect(r).toMatch(/identité qu'un escroc emprunterait/);
  });

  it("aucun nom de tiers dans la fiche, en clair comme en masqué", async () => {
    const c = await carte();
    for (const nom of TIERS) expect(c.textContent).not.toContain(nom);
    fireEvent.click(screen.getAllByRole("switch", { name: "Afficher masqué" })[0]);
    for (const nom of TIERS) expect(c.textContent).not.toContain(nom);
  });

  it("sans confirmation ni donnée : lien pour confirmer", async () => {
    m.trouvailles.mockResolvedValue([]);
    m.origines.mockRejectedValue(new api.ErreurApi("RESEAU", "x", 0));
    m.fiche.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "x", 409));
    render(<Escroc />);
    expect(await screen.findByRole("link", { name: "Confirmer mes données" })).toBeTruthy();
  });
});
