// Bandeau « Mode démo » : affiché seulement quand le serveur dit qu'un fournisseur d'IA
// externe est actif. Le client ne reçoit qu'un booléen. Données inventées.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../src/api/analyse";
import { BandeauFournisseur, TEXTE_MODE_DEMO } from "./BandeauFournisseur";
import { ETAT_TERMINE, SESSION } from "./pages/fixtures";

vi.mock("../../src/api/analyse", async (original) => {
  const vrai = await original<typeof import("../../src/api/analyse")>();
  return Object.fromEntries(Object.entries(vrai).map(([nom, valeur]) =>
    [nom, nom === "ErreurApi" ? valeur : vi.fn()]));
});

const m = vi.mocked(api);

beforeEach(() => {
  vi.resetAllMocks();
  m.sessionCourante.mockReturnValue(SESSION);
});
afterEach(cleanup);

describe("BandeauFournisseur", () => {
  it("fournisseur externe actif : bandeau discret", async () => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, fournisseurExterne: true });
    render(<BandeauFournisseur />);
    const note = await screen.findByRole("note");
    expect(note.textContent).toBe(TEXTE_MODE_DEMO);
    expect(TEXTE_MODE_DEMO).toBe(
      "Mode démo : l'analyse utilise un service d'IA externe ; seules des données masquées lui sont envoyées.");
  });

  it("Ollama local : rien", async () => {
    m.etatAnalyse.mockResolvedValue(ETAT_TERMINE);
    const { container } = render(<BandeauFournisseur />);
    await waitFor(() => expect(m.etatAnalyse).toHaveBeenCalledWith(SESSION));
    expect(container.textContent).toBe("");
  });

  it("pas de session ou erreur : rien, sans erreur affichée", async () => {
    m.sessionCourante.mockImplementation(() => { throw new api.ErreurApi("SESSION_ABSENTE", "x", 0); });
    const { container } = render(<BandeauFournisseur />);
    expect(container.textContent).toBe("");
    cleanup();
    m.sessionCourante.mockReturnValue(SESSION);
    m.etatAnalyse.mockRejectedValue(new api.ErreurApi("RESEAU", "x", 0));
    const second = render(<BandeauFournisseur />);
    await waitFor(() => expect(m.etatAnalyse).toHaveBeenCalled());
    expect(second.container.textContent).toBe("");
  });
});
