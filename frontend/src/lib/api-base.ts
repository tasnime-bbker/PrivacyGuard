export function apiBaseForPage(configuredBase: string, relativeBase: string): string {
  if (process.env.NODE_ENV === "development" && typeof window !== "undefined"
      && window.location.protocol === "https:" && /^http:\/\//i.test(configuredBase)) {
    return relativeBase;
  }
  return configuredBase;
}
