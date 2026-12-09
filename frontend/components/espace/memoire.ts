// Mémoire du parcours, par session de collecte, dans le navigateur (sessionStorage).
// Le stockage peut être bloqué (navigation privée, politique du navigateur) : chaque accès
// est protégé, et l'on retombe alors sur la règle sans mémoire.

const cleRisqueVu = (session: string) => `pg-espace:risque-vu:${session}`;

/** Retient que la page « Mon risque » a été ouverte pour cette session. */
export function marquerRisqueVu(session: string): void {
  try {
    window.sessionStorage.setItem(cleRisqueVu(session), "1");
  } catch {
    // stockage indisponible : rien n'est retenu
  }
}

/** La page « Mon risque » a-t-elle déjà été ouverte pour cette session ? */
export function risqueVu(session: string): boolean {
  try {
    return window.sessionStorage.getItem(cleRisqueVu(session)) === "1";
  } catch {
    return false;
  }
}
