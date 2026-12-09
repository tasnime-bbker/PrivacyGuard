// Les 4 états d'une page : chargement, vide, erreur avec « Réessayer », données.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErreurApi } from "../../src/api/analyse";
import { Requete, useRequete } from "./Etats";

afterEach(cleanup);

function Page({ charger, estVide }: { charger: () => Promise<string[]>; estVide?: (d: string[]) => boolean }) {
  const requete = useRequete(charger, estVide);
  return (
    <Requete requete={requete} vide={{ titre: "Aucune donnée", texte: "Rien à montrer pour l'instant." }}>
      {(donnees) => <ul>{donnees.map((d) => <li key={d}>{d}</li>)}</ul>}
    </Requete>
  );
}

function differe<T>() {
  let resoudre!: (v: T) => void;
  let rejeter!: (e: unknown) => void;
  const promesse = new Promise<T>((ok, ko) => { resoudre = ok; rejeter = ko; });
  return { promesse, resoudre, rejeter };
}

describe("Requete", () => {
  it("chargement puis données", async () => {
    const d = differe<string[]>();
    render(<Page charger={() => d.promesse} />);
    expect(screen.getByRole("status").textContent).toMatch(/chargement/i);
    await act(async () => d.resoudre(["une", "deux"]));
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["une", "deux"]);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("vide quand il n'y a rien", async () => {
    render(<Page charger={async () => []} estVide={(d) => d.length === 0} />);
    expect(await screen.findByText("Aucune donnée")).toBeTruthy();
    expect(screen.getByText("Rien à montrer pour l'instant.")).toBeTruthy();
  });

  it("erreur puis « Réessayer » relance le chargement", async () => {
    const charger = vi.fn()
      .mockRejectedValueOnce(new ErreurApi("RESEAU", "Le serveur ne répond pas.", 0))
      .mockResolvedValueOnce(["revenu"]);
    render(<Page charger={charger} />);
    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toContain("Le serveur ne répond pas.");
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Réessayer" })));
    expect(await screen.findByText("revenu")).toBeTruthy();
    expect(charger).toHaveBeenCalledTimes(2);
  });

  it("une erreur inattendue garde un message générique", async () => {
    render(<Page charger={async () => { throw new Error("détail interne"); }} />);
    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).not.toContain("détail interne");
    expect(alerte.textContent).toMatch(/inattendue/i);
  });

  it.each([
    ["SESSION_ABSENTE", "/check"],
    ["COLLECTE_EN_COURS", "/results"],
    ["ANALYSE_NON_LANCEE", "/espace/donnees"],
    ["AUCUNE_CONFIRMATION", "/espace/donnees"],
  ])("une étape manquante (%s) devient un état vide avec un lien", async (code, lien) => {
    render(<Page charger={async () => { throw new ErreurApi(code, "message du serveur", 409); }} />);
    const lienEtape = await screen.findByRole("link");
    expect(lienEtape.getAttribute("href")).toBe(lien);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("masquage indisponible : explication sans « Réessayer »", async () => {
    render(<Page charger={async () => { throw new ErreurApi("MASQUAGE_INDISPONIBLE", "Masquage absent.", 503); }} />);
    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toMatch(/aucun texte n'est envoyé/i);
    expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull();
  });

  it("ignore une réponse arrivée après le démontage", async () => {
    const d = differe<string[]>();
    const erreurConsole = vi.spyOn(console, "error").mockImplementation(() => {});
    const { unmount } = render(<Page charger={() => d.promesse} />);
    unmount();
    await act(async () => d.resoudre(["tard"]));
    expect(erreurConsole).not.toHaveBeenCalled();
    erreurConsole.mockRestore();
  });
});
