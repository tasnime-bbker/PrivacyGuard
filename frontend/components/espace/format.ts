// Mise en forme française des dates et des nombres des pages de l'espace.

const DATE = new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" });
const DATE_COURTE = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });

/** « 30/11/2026 » ; le texte reçu tel quel s'il n'est pas une date. */
export function date(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : DATE.format(d);
}

/** « 1 déc. » : étiquette d'axe. */
export function dateCourte(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : DATE_COURTE.format(d);
}

export function nombre(n: number): string {
  return n.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
}

/** Une probabilité 0-1 en pourcentage entier. */
export function pourcent(probabilite: number): number {
  return Math.round(Math.max(0, Math.min(1, probabilite)) * 100);
}

/** « 1 trouvaille », « 3 trouvailles ». */
export function pluriel(n: number, singulier: string, pluriel = `${singulier}s`): string {
  return `${n} ${n > 1 ? pluriel : singulier}`;
}

/** Nom d'un site tel qu'affiché : un domaine que le serveur n'a pas pu montrer devient lisible. */
export function nomSite(domaine: string): string {
  if (domaine === "site_non_classe") return "Site non identifié";
  if (!domaine || domaine === "inconnu.local") return "Source non identifiée";
  return domaine;
}

const SANS_NOM = new Set(["", "inconnu.local", "site_non_classe"]);

/**
 * Nom de la source d'une trouvaille, partout où un domaine est affiché : le domaine,
 * ou l'agent qui l'a trouvée quand le domaine est inconnu ou masqué.
 */
export function nomSource(t: { domaine: string; agent?: string }): string {
  return SANS_NOM.has(t.domaine) && t.agent ? t.agent : nomSite(t.domaine);
}
