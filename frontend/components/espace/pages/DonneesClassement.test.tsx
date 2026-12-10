// Bandeaux de classement : le texte vaut pour le modèle local comme pour le service externe.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { ETAT_TERMINE, SESSION, TROUVAILLES } from "./fixtures";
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
  m.trouvailles.mockResolvedValue(TROUVAILLES);
});
afterEach(cleanup);

describe("Donnees : bandeaux de classement", () => {
  it.each(["degrade", "partiel"] as const)("%s : parle du modèle d'IA, pas du modèle local", async (classement) => {
    m.etatAnalyse.mockResolvedValue({ ...ETAT_TERMINE, classement });
    render(<Donnees />);
    const bandeau = (await screen.findByText(/Classement (dégradé|partiel)/)).textContent ?? "";
    expect(bandeau).toContain("le modèle d'IA");
    expect(bandeau).not.toContain("modèle local");
  });
});
