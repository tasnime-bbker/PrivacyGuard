// Affichage en clair dans les pages : texte d'origine surligné, source lisible au lieu
// d'un domaine inconnu, homonyme probable, fiche « ce qu'un escroc sait ».
// Données INVENTÉES uniquement (domaines .example / .test).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import type { Origines } from "../../../src/api/analyseTypes";
import { FournisseurAffichage } from "../clair/Affichage";
import { Donnees } from "./Donnees";
import { Escroc } from "./Escroc";
import { TableauExposition } from "./TableauExposition";
import { ETAT_TERMINE, SESSION, risque as risqueFictif, trouvaille } from "./fixtures";

vi.mock("../../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

vi.mock("../liege/polices", () => ({ manuscrite: { variable: "police-manuscrite" }, machine: { variable: "police-machine" } }));

const m = vi.mocked(api);
const NOM = "Lina Testeur";
const EMAIL = "lina.testeur@exemple.test";

const LISTE = [
  trouvaille("t-1", { domaine: "annuaire.example", extrait: "<USER_PERSON>, joignable à <USER_EMAIL>",
    agent: "Recherche web", rubrique: "coordonnees" }),
  trouvaille("t-2", { domaine: "inconnu.local", agent: "IDCrawl · Public Records", statut: "to_review",
    probabilite: 0, nomSeul: true, homonymeProbable: true, extrait: "<USER_PERSON>, Ville Fictive" }),
];
const ORIGINES: Origines = {
  identifiants: [{ type: "name", valeur: NOM }, { type: "email", valeur: EMAIL }],
  comptes: [],
  relations: [],
  origines: {
    "t-1": { texte: `${NOM}, joignable à ${EMAIL}`, url: "https://annuaire.example/f", titre: "", identifiants: [0, 1] },
    "t-2": { texte: `${NOM}, Ville Fictive`, url: "https://idcrawl.example/x", titre: "", identifiants: [0] },
  },
};

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
  m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
  m.trouvailles.mockResolvedValue(LISTE);
  m.risque.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "x", 409));
});
afterEach(cleanup);

describe("Données en clair", () => {
  it("texte d'origine surligné ; « Afficher masqué » revient aux jetons", async () => {
    m.origines.mockResolvedValue(ORIGINES);
    const { container } = render(<FournisseurAffichage><Donnees /></FournisseurAffichage>);
    expect((await screen.findByText(EMAIL)).getAttribute("data-marque")).toBe("moi");
    fireEvent.click(screen.getByRole("switch", { name: "Afficher masqué" }));
    expect(screen.queryByText(EMAIL)).toBeNull();
    expect(container.querySelectorAll("[data-jeton]").length).toBeGreaterThan(0);
  });

  it("domaine inconnu : l'agent est nommé ; homonyme probable signalé", async () => {
    m.origines.mockResolvedValue(ORIGINES);
    render(<FournisseurAffichage><Donnees /></FournisseurAffichage>);
    expect(await screen.findByText("IDCrawl · Public Records")).toBeTruthy();
    expect(screen.queryByText("inconnu.local")).toBeNull();
    expect(screen.getByText("Homonyme probable")).toBeTruthy();
  });

  it("texte d'origine indisponible : l'extrait masqué, sans erreur", async () => {
    m.origines.mockRejectedValue(new api.ErreurApi("RESEAU", "x", 0));
    const { container } = render(<Donnees />);
    await screen.findByText("IDCrawl · Public Records");
    expect(container.querySelectorAll("[data-jeton]").length).toBeGreaterThan(0);
    expect(screen.queryByRole("switch")).toBeNull();
    // L'échec n'est plus silencieux : c'est ce silence qui avait caché la panne (500).
    expect(await screen.findByText(/Texte d'origine indisponible/)).toBeTruthy();
  });
});

describe("Ce qu'un escroc sait (en clair)", () => {
  it("valeurs réelles par type avec leur source ; l'homonyme n'y figure pas", async () => {
    m.origines.mockResolvedValue(ORIGINES);
    m.fiche.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "Confirmez au moins une trouvaille.", 409));
    const { container } = render(<FournisseurAffichage><Escroc /></FournisseurAffichage>);
    expect(await screen.findByText(EMAIL)).toBeTruthy();
    const nom = container.querySelector('[data-groupe="nom"]');
    expect(nom?.textContent).toContain(NOM);
    expect(nom?.textContent).toContain("annuaire.example");
    expect(nom?.textContent).not.toContain("IDCrawl");
  });
});

describe("Tableau d'exposition en clair", () => {
  it("fiches et panneau de détail montrent le texte d'origine ; la source nomme l'agent", async () => {
    m.origines.mockResolvedValue(ORIGINES);
    m.fiche.mockRejectedValue(new api.ErreurApi("AUCUNE_CONFIRMATION", "x", 409));
    m.risque.mockResolvedValue(risqueFictif());
    const { container } = render(<FournisseurAffichage><TableauExposition /></FournisseurAffichage>);
    expect((await screen.findAllByText(EMAIL))[0].getAttribute("data-marque")).toBe("moi");
    expect(screen.getByRole("switch", { name: "Afficher masqué" })).toBeTruthy();
    expect(container.textContent).not.toContain("inconnu.local");
    fireEvent.click(screen.getAllByRole("button", { name: "annuaire.example" })[0]);
    expect((await screen.findAllByText(EMAIL)).length).toBeGreaterThan(1);
  });
});
