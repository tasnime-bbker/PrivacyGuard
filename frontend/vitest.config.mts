import { defineConfig } from "vitest/config";

// Tests du frontend : composants React dans jsdom, client API avec un `fetch` simulé.
export default defineConfig({
  oxc: { jsx: { runtime: "automatic" } },
  test: {
    environment: "jsdom",
    include: ["**/*.test.ts", "**/*.test.tsx"],
    exclude: ["node_modules/**", ".next/**", ".next-production/**"],
    css: { modules: { classNameStrategy: "non-scoped" } },
  },
});
