import { afterEach, expect, test, vi } from "vitest";

import { apiBaseForPage } from "./api-base";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

test("an HTTPS dev page sends HTTP backend requests through the same-origin proxy", () => {
  vi.stubEnv("NODE_ENV", "development");
  vi.stubGlobal("window", { location: { protocol: "https:" } });

  expect(apiBaseForPage("http://localhost:8000/api", "/api")).toBe("/api");
  expect(apiBaseForPage("http://localhost:8000", "")).toBe("");
  expect(apiBaseForPage("https://api.example.org", "/api")).toBe("https://api.example.org");
});

test("an HTTP dev page uses the configured backend base", () => {
  vi.stubEnv("NODE_ENV", "development");
  vi.stubGlobal("window", { location: { protocol: "http:" } });

  expect(apiBaseForPage("http://localhost:8000/api", "/api")).toBe("http://localhost:8000/api");
});
