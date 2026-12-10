// Affichage en clair pour le propriétaire : alignement jeton ↔ texte, surlignage de ses
// identifiants, fiche « ce qu'un escroc sait », interrupteur « Afficher masqué ».
// Données INVENTÉES uniquement (domaines .example / .test).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { Origines, Trouvaille } from "../../../src/api/analyseTypes";
import { trouvaille } from "../pages/fixtures";
import { FournisseurAffichage, InterrupteurMasque, TexteClair } from "./Affichage";
import { surfacesTiers } from "./alignement";
import { construireFicheClaire, nomSource } from "./fiche";
import { decouper } from "./surlignage";

afterEach(cleanup);

const NOM = "Lina Testeur";
const EMAIL = "lina.testeur@exemple.test";
const IDENTIFIANTS: Origines["identifiants"] = [
  { type: "name", valeur: NOM }, { type: "email", valeur: EMAIL }, { type: "handle", valeur: "lina_t" },
];

describe("surfacesTiers", () => {
  it("retrouve le nom d'un tiers sous son jeton", () => {
    expect(surfacesTiers("Merci <OTHER_PERSON_1> et <USER_PERSON> !", `Merci  Karim Exemple\net ${NOM} !`))
      .toEqual(["Karim Exemple"]);
  });

  it("gère l'extrait coupé (…) et plusieurs tiers", () => {
    const origine = "Photo avec Ada Fictive, Bob Inventé et Lina Testeur au club des échecs du quartier";
    expect(surfacesTiers("Photo avec <OTHER_PERSON_1>, <OTHER_PERSON_2> et <USER_PERSON> au club…", origine))
      .toEqual(["Ada Fictive", "Bob Inventé"]);
  });

  it("échec d'alignement : null (le texte sera montré sans style tiers)", () => {
    expect(surfacesTiers("Texte <OTHER_PERSON_1> différent", "Rien à voir ici")).toBeNull();
  });

  it("sans jeton tiers : liste vide", () => {
    expect(surfacesTiers("Bonjour <USER_PERSON>", `Bonjour ${NOM}`)).toEqual([]);
  });
});

describe("decouper", () => {
  it("surligne les identifiants de l'utilisateur, sans tenir compte de la casse", () => {
    const morceaux = decouper(`Contact : ${EMAIL.toUpperCase()} (${NOM})`, IDENTIFIANTS, []);
    expect(morceaux.filter((m) => m.marque === "moi").map((m) => m.type)).toEqual(["email", "name"]);
    expect(morceaux.map((m) => m.texte).join("")).toBe(`Contact : ${EMAIL.toUpperCase()} (${NOM})`);
  });

  it("un mot du nom seul est aussi surligné ; les tiers ont leur propre marque", () => {
    const morceaux = decouper("Lina et Karim Exemple", IDENTIFIANTS, ["Karim Exemple"]);
    expect(morceaux).toEqual([
      { texte: "Lina", marque: "moi", type: "name" }, { texte: " et " },
      { texte: "Karim Exemple", marque: "tiers" },
    ]);
  });

  it("un mot du nom à l'intérieur d'un autre mot n'est pas surligné", () => {
    expect(decouper("Linaria", IDENTIFIANTS, [])).toEqual([{ texte: "Linaria" }]);
  });
});

const ORIGINES: Origines = {
  identifiants: IDENTIFIANTS,
  comptes: [{ plateforme: "Instagram", url: "https://photos.example/lina_t", nom: NOM }],
  relations: [],
  origines: {
    "t-1": { texte: `${NOM}, joignable à ${EMAIL}`, url: "https://annuaire.example/f", titre: "", identifiants: [0, 1] },
    "t-2": { texte: `${NOM} au hackathon d'automne`, url: "https://evenements.example/e/1", titre: "", identifiants: [0] },
    "t-3": { texte: `Profil de lina_t`, url: "https://photos.example/lina_t", titre: "", identifiants: [2] },
    "t-4": { texte: `${NOM}, habite à Ville Fictive`, url: "https://registre.example/x", titre: "", identifiants: [0] },
    "t-5": { texte: `${NOM} certifiée`, url: "https://certifs.example/c/9", titre: "", identifiants: [0] },
  },
};

function liste(): Trouvaille[] {
  return [
    trouvaille("t-1", { domaine: "annuaire.example", categorie: "contact", rubrique: "coordonnees", statut: "confirmed" }),
    trouvaille("t-2", { domaine: "evenements.example", categorie: "other", rubrique: "agenda", statut: "confirmed" }),
    trouvaille("t-3", { domaine: "photos.example", categorie: "old_account", rubrique: "comptes", statut: "confirmed",
      agent: "Instagram" }),
    trouvaille("t-4", { domaine: "inconnu.local", categorie: "contact", rubrique: "lieux", statut: "to_review",
      probabilite: 0.7, agent: "IDCrawl · Public Records" }),
    trouvaille("t-5", { domaine: "certifs.example", categorie: "identity", rubrique: "etudes_travail", statut: "rejected" }),
  ];
}

describe("construireFicheClaire", () => {
  it("dédoublonne et groupe les valeurs réelles par type, avec leurs sources", () => {
    const groupes = construireFicheClaire(liste(), ORIGINES);
    const groupe = (cle: string) => groupes.find((g) => g.cle === cle);
    expect(groupe("nom")?.entrees).toEqual([
      expect.objectContaining({ valeur: NOM, sources: ["annuaire.example", "evenements.example", "IDCrawl · Public Records"] }),
    ]);
    expect(groupe("email")?.entrees.map((e) => e.valeur)).toEqual([EMAIL]);
    expect(groupe("pseudo")?.entrees).toEqual([expect.objectContaining({ valeur: "lina_t (Instagram)" })]);
    // Le compte choisi et la trouvaille « compte » ont la même adresse : une seule entrée.
    expect(groupe("comptes")?.entrees.map((e) => e.valeur)).toEqual(["Instagram : photos.example/lina_t"]);
    expect(groupe("agenda")?.entrees.map((e) => e.valeur)).toEqual([`${NOM} au hackathon d'automne`]);
    expect(groupe("lieux")?.entrees).toEqual([expect.objectContaining({ aConfirmer: true })]);
    // Une trouvaille écartée (« pas moi ») n'alimente pas la fiche.
    expect(groupe("etudes_travail")).toBeUndefined();
  });

  it("un homonyme probable ou une trouvaille peu probable n'alimente pas la fiche", () => {
    const t = [trouvaille("t-4", { domaine: "registre.example", categorie: "contact", rubrique: "lieux",
      statut: "to_review", probabilite: 0.7, homonymeProbable: true }),
    trouvaille("t-2", { domaine: "evenements.example", categorie: "other", rubrique: "agenda", statut: "to_review",
      probabilite: 0.2 })];
    const groupes = construireFicheClaire(t, ORIGINES);
    expect(groupes.find((g) => g.cle === "lieux")).toBeUndefined();
    expect(groupes.find((g) => g.cle === "agenda")).toBeUndefined();
  });

  it("source : le domaine, ou l'agent quand le domaine est inconnu", () => {
    expect(nomSource(trouvaille("a", { domaine: "inconnu.local", agent: "Recherche web" }))).toBe("Recherche web");
    expect(nomSource(trouvaille("a", { domaine: "inconnu.local" }))).toBe("Source non identifiée");
    expect(nomSource(trouvaille("a", { domaine: "blog.example", agent: "Recherche web" }))).toBe("blog.example");
  });
});

describe("TexteClair et interrupteur", () => {
  const t = trouvaille("t-9", { extrait: "Merci <OTHER_PERSON_1> et <USER_PERSON>" });
  const origine = { texte: `Merci Karim Exemple et ${NOM}`, url: "https://blog.example/x", titre: "", identifiants: [0] };

  function rendu(avecOrigine = true) {
    return render(
      <FournisseurAffichage>
        <InterrupteurMasque />
        <TexteClair extrait={t.extrait} origine={avecOrigine ? origine : undefined} identifiants={IDENTIFIANTS} />
      </FournisseurAffichage>,
    );
  }

  it("montre le texte d'origine, identifiants surlignés, tiers discrets", () => {
    const { container } = rendu();
    expect(screen.getByText(NOM).getAttribute("data-marque")).toBe("moi");
    expect(screen.getByText("Karim Exemple").getAttribute("data-marque")).toBe("tiers");
    expect(container.querySelector("[data-jeton]")).toBeNull();
  });

  it("« Afficher masqué » revient aux jetons, sans rien garder ailleurs qu'en mémoire", () => {
    const { container } = rendu();
    fireEvent.click(screen.getByRole("switch", { name: "Afficher masqué" }));
    expect(screen.queryByText(NOM)).toBeNull();
    expect(container.querySelectorAll("[data-jeton]")).toHaveLength(2);
    expect(window.localStorage.length + window.sessionStorage.length).toBe(0);
  });

  it("sans texte d'origine : l'extrait masqué", () => {
    const { container } = rendu(false);
    expect(container.querySelectorAll("[data-jeton]")).toHaveLength(2);
  });
});
