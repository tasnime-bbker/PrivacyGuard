"use client";

import Link from "next/link";
import { useId, type ReactNode } from "react";
import { ErreurApi, historiqueSimulation, risque, sessionCourante, trouvailles } from "../../../src/api/analyse";
import type { Action, HistoriqueSimulation, Risque, Trouvaille } from "../../../src/api/analyseTypes";
import { BadgeNiveau } from "../Badge";
import { Barre } from "../Barre";
import { Carte } from "../Carte";
import { Courbe } from "../Courbe";
import { EnTetePage } from "../EnTete";
import { Requete, useRequete } from "../Etats";
import styles from "../espace.module.css";
import { nombre, nomSite, pluriel } from "../format";
import { libelle } from "../libelles";
import { risqueVu } from "../memoire";

type Donnees =
  | { lancee: false }
  | {
    lancee: true; risque: Risque; trouvailles: Trouvaille[]; simulations: HistoriqueSimulation | null;
    /** La page « Mon risque » a déjà été ouverte pendant cette session. */
    risqueVu: boolean;
  };

async function charger(): Promise<Donnees> {
  const session = sessionCourante();
  try {
    const [r, t, simulations] = await Promise.all([
      risque(session),
      trouvailles(session),
      historiqueSimulation(session).catch(() => null), // facultatif : la page reste utile sans lui
    ]);
    return { lancee: true, risque: r, trouvailles: t, simulations, risqueVu: risqueVu(session) };
  } catch (e) {
    // Pas encore d'analyse : ce n'est pas une erreur, c'est l'étape 1 du parcours.
    if (e instanceof ErreurApi && e.code === "ANALYSE_NON_LANCEE") return { lancee: false };
    throw e;
  }
}

const aVerifier = (t: Trouvaille) => t.statut === "new" || t.statut === "to_review";

// --- Parcours ----------------------------------------------------------------------------
const ETAPES = [
  { titre: "Analyser", texte: "Vos données sont masquées, puis chaque résultat est classé." },
  { titre: "Confirmer « c'est moi »", texte: "Vous indiquez ce qui vous concerne vraiment." },
  { titre: "Voir mon risque", texte: "Le score explique d'où vient votre exposition." },
  { titre: "Agir", texte: "Chaque action du plan fait baisser le score." },
] as const;

const SUIVANTE = [
  { href: "/espace/donnees", texte: "Analyser mes résultats" },
  { href: "/espace/donnees", texte: "Confirmer mes trouvailles" },
  { href: "/espace/risque", texte: "Voir mon risque" },
  { href: "/espace/actions", texte: "Continuer mon plan d'action" },
] as const;

/** Étape en cours (0 à 3), ou -1 quand tout est fait. Calculée sur les vraies données. */
export function etapeCourante(d: Donnees): number {
  if (!d.lancee) return 0;
  if (d.trouvailles.some(aVerifier)) return 1;
  if (d.risque.evaluation.actions.length === 0) return -1;
  return d.risque.actionsFaites.length > 0 || d.risqueVu ? 3 : 2;
}

function Parcours({ courante }: { courante: number }) {
  const etat = (i: number) => (courante === -1 || i < courante ? "terminee" : i === courante ? "en_cours" : "a_venir");
  const TEXTE_ETAT = { terminee: "étape terminée", en_cours: "étape en cours", a_venir: "étape à venir" } as const;
  const suivante = courante >= 0 ? SUIVANTE[courante] : null;
  return (
    <Carte titre="Votre parcours">
      <ol className={styles.parcours} aria-label="Votre parcours en 4 étapes">
        {ETAPES.map((e, i) => (
          <li key={e.titre} data-etat={etat(i)} aria-current={etat(i) === "en_cours" ? "step" : undefined}>
            <span className={styles.parcoursNumero} aria-hidden="true">{etat(i) === "terminee" ? "✓" : i + 1}</span>
            <span className={styles.parcoursTexte}>
              <b data-titre="">{e.titre}</b>
              <span className={styles.sousTexte}>{e.texte}</span>
              <span className={styles.masque}>{` (${TEXTE_ETAT[etat(i)]})`}</span>
            </span>
          </li>
        ))}
      </ol>
      {suivante
        ? (
          <p className={styles.ligneBoutons}>
            <Link className={styles.bouton} data-variante="primary" data-taille="grand" href={suivante.href}>
              {suivante.texte}
            </Link>
          </p>
        )
        : <p className={styles.explication}>Parcours terminé : toutes vos trouvailles sont vérifiées et le plan d'action est traité.</p>}
    </Carte>
  );
}

/** Actions du plan, avec les sites visés ; deux actions identiques (même code, mêmes sites)
 *  n'en font qu'une, dont le gain est la somme. Ordre : celui du plan (rang le plus petit). */
export function actionsDistinctes(actions: Action[], liste: Trouvaille[]) {
  const sitesDe = new Map(liste.map((t) => [t.id, nomSite(t.domaine)]));
  const groupes = new Map<string, { action: Action; sites: string[]; gain: number; nombre: number }>();
  for (const a of [...actions].sort((x, y) => x.rang - y.rang)) {
    const sites = [...new Set(a.trouvailles.map((id) => sitesDe.get(id)).filter((s): s is string => !!s))].sort();
    const cle = `${a.code}|${sites.join(",")}`;
    const existant = groupes.get(cle);
    if (existant) groupes.set(cle, { ...existant, gain: existant.gain + a.gain, nombre: existant.nombre + 1 });
    else groupes.set(cle, { action: a, sites, gain: a.gain, nombre: 1 });
  }
  return [...groupes.values()];
}

function Indicateur({ libelle: nom, valeur, grand, children }: {
  libelle: string; valeur: ReactNode; grand?: boolean; children?: ReactNode;
}) {
  const id = useId();
  return (
    <section className={`${styles.carte} ${styles.kpi}`} aria-labelledby={id} data-grand={grand || undefined}>
      <p id={id} className={styles.kpiLibelle}>{nom}</p>
      <p className={styles.kpiValeur}>{valeur}</p>
      {children}
    </section>
  );
}

export function TableauDeBord() {
  const requete = useRequete(charger, (d) => d.lancee && d.trouvailles.length === 0);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Tableau de bord" sousTitre="Où vous en êtes, et la prochaine chose à faire" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          <>Suivez le <b>parcours en 4 étapes</b> : le bouton mène toujours à l'étape suivante.</>,
          <>Votre <b>score d'exposition</b> va de 0 (rien de visible) à 100 (très exposé).</>,
          <>Les <b>actions principales</b> sont celles qui font le plus baisser le score.</>,
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Rien n'a été trouvé à votre sujet",
        texte: "La recherche n'a relevé aucune information vous concernant : il n'y a pas de score à calculer.",
        lien: { href: "/espace/donnees", texte: "Voir mes données" },
      }}>
        {(d) => (
          <>
            <Parcours courante={etapeCourante(d)} />
            {d.lancee && <Synthese risque={d.risque} trouvailles={d.trouvailles} simulations={d.simulations} />}
          </>
        )}
      </Requete>
    </div>
  );
}

function Synthese({ risque: r, trouvailles: t, simulations }: {
  risque: Risque; trouvailles: Trouvaille[]; simulations: HistoriqueSimulation | null;
}) {
  const e = r.evaluation;
  const confirmees = t.filter((x) => x.statut === "confirmed").length;
  const restantes = t.filter(aVerifier).length;
  const ordonnees = [...e.actions].sort((a, b) => a.rang - b.rang);
  const premiere = ordonnees[0];
  const principales = actionsDistinctes(e.actions, t).slice(0, 3);
  const signales = simulations?.resultats.filter((s) => s.issue === "signale").length ?? 0;
  return (
    <>
      <div className={styles.grille} data-colonnes="3">
        <Indicateur libelle="Score d'exposition" valeur={e.score} grand>
          <BadgeNiveau niveau={e.niveau} />
          <p className={styles.kpiDetail}>sur 100 : plus il est bas, mieux c'est</p>
        </Indicateur>
        <Indicateur libelle="À vérifier" valeur={restantes}>
          <p className={styles.kpiDetail}>
            {restantes > 0 ? "à confirmer dans « Mes données exposées »" : "toutes vos trouvailles sont vérifiées"}
          </p>
        </Indicateur>
        <Carte titre="Mes 3 actions principales">
          {ordonnees.length === 0
            ? <p className={styles.discret}>Aucune action à faire pour l'instant.</p>
            : (
              <ol className={styles.actionsCles}>
                {principales.map((g) => (
                  <li key={g.action.rang}>
                    <b>{libelle("action", g.action.code)}</b>
                    {g.sites.length > 0 && <span>{` — ${g.sites.join(", ")}`}</span>}
                    {g.nombre > 1 && <span>{` × ${g.nombre}`}</span>}
                    <span className={styles.gain}>{`−${nombre(g.gain)} pts`}</span>
                  </li>
                ))}
              </ol>
            )}
          <p className={styles.ligneBoutons}>
            <Link className={styles.bouton} href="/espace/actions">Voir tout le plan d'action</Link>
          </p>
        </Carte>
      </div>
      <div className={styles.grille} data-colonnes="3">
        <Indicateur libelle="Données trouvées" valeur={t.length}>
          <p className={styles.kpiDetail}>{`dont ${confirmees} confirmée${confirmees > 1 ? "s" : ""}`}</p>
        </Indicateur>
        <Indicateur libelle="Actions restantes" valeur={e.actions.length}>
          {premiere && <p className={styles.kpiDetail}>{`la première : −${nombre(premiere.gain)} pts`}</p>}
        </Indicateur>
        <Indicateur libelle="Simulations repérées" valeur={simulations === null ? "Indisponible"
          : simulations.resultats.length === 0 ? "Aucune" : `${signales} / ${simulations.resultats.length}`}>
          {simulations && <p className={styles.kpiDetail}>{`niveau actuel : ${simulations.niveau}`}</p>}
        </Indicateur>
      </div>
      <div className={styles.grille} data-colonnes="2">
        <Carte titre="Évolution du score" note={pluriel(r.historique.length, "calcul")}>
          {r.historique.length > 1
            ? <Courbe titre="Évolution du score" points={r.historique} />
            : <p className={styles.discret}>
              Pas encore d'évolution : le score est recalculé à chaque décision et à chaque action faite.
            </p>}
        </Carte>
        <Carte titre="Risque par type d'attaque">
          {e.scenarios.length === 0
            ? <p className={styles.discret}>Aucun type d'attaque ne ressort pour l'instant.</p>
            : e.scenarios.map((s) => (
              <Barre key={s.scenario} libelle={libelle("scenarioRisque", s.scenario)} valeur={s.score} ton={s.niveau} />
            ))}
        </Carte>
      </div>
    </>
  );
}
