// Page « Ce qu'un escroc sait de vous » : lien vers le tableau d'exposition complet.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as api from "../../../src/api/analyse";
import { FICHE, SESSION } from "./fixtures";
import { Escroc } from "./Escroc";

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

it("la carte des liens mène au tableau d'exposition", async () => {
  m.fiche.mockResolvedValue(FICHE);
  render(<Escroc />);
  const carte = await screen.findByRole("region", { name: "Carte des liens" });
  expect(within(carte).getByRole("link", { name: "Ouvrir le tableau d'exposition complet" }).getAttribute("href"))
    .toBe("/espace/tableau");
});
