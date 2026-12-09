"use client";

import { useId, type ReactNode } from "react";
import { historiqueSimulation, risque, sessionCourante, trouvailles } from "../../../src/api/analyse";
import { BadgeNiveau } from "../Badge";
import { Barre } from "../Barre";
import { Carte } from "../Carte";
import { Courbe } from "../Courbe";
import { EnTetePage } from "../EnTete";
import { Requete, useRequete } from "../Etats";
import styles from "../espace.module.css";
import { pluriel } from "../format";
import { libelle } from "../libelles";

async function charger() {
  const session = sessionCourante();
  const [r, t, simulations] = await Promise.all([
    risque(session),
    trouvailles(session),
    historiqueSimulation(session).catch(() => null), // facultatif : la page reste utile sans lui
  ]);
  return { risque: r, trouvailles: t, simulations };
}

function Indicateur({ libelle: nom, valeur, children }: { libelle: string; valeur: ReactNode; children?: ReactNode }) {
  const id = useId();
  return (
    <section className={`${styles.carte} ${styles.kpi}`} aria-labelledby={id}>
      <p id={id} className={styles.kpiLibelle}>{nom}</p>
      <p className={styles.kpiValeur}>{valeur}</p>
      {children}
    </section>
  );
}

export function TableauDeBord() {
  const requete = useRequete(charger, (d) => d.trouvailles.length === 0);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Tableau de bord" sousTitre="Vue d'ensemble de votre exposition en ligne" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          <>Regardez votre <b>score d'exposition</b> (0 = rien de visible, 100 = très exposé).</>,
          <>Ouvrez <b>Mon risque</b> pour comprendre d'où vient le score.</>,
          <>Suivez le <b>Plan d'action</b> : chaque action fait baisser le score.</>,
          <>Entraînez-vous avec une <b>simulation</b> pour repérer les arnaques.</>,
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Rien n'a été trouvé à votre sujet",
        texte: "La recherche n'a relevé aucune information vous concernant : il n'y a pas de score à calculer.",
        lien: { href: "/espace/donnees", texte: "Voir mes données" },
      }}>
        {({ risque: r, trouvailles: t, simulations }) => {
          const e = r.evaluation;
          const confirmees = t.filter((x) => x.statut === "confirmed").length;
          const premiere = [...e.actions].sort((a, b) => a.rang - b.rang)[0];
          const signales = simulations?.resultats.filter((s) => s.issue === "signale").length ?? 0;
          return (
            <>
              <div className={styles.grille} data-colonnes="4">
                <Indicateur libelle="Score d'exposition" valeur={e.score}><BadgeNiveau niveau={e.niveau} /></Indicateur>
                <Indicateur libelle="Données trouvées" valeur={t.length}>
                  <p className={styles.kpiDetail}>{`dont ${confirmees} confirmée${confirmees > 1 ? "s" : ""}`}</p>
                </Indicateur>
                <Indicateur libelle="Actions restantes" valeur={e.actions.length}>
                  {premiere && <p className={styles.kpiDetail}>{`la première : −${premiere.gain} pts`}</p>}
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
        }}
      </Requete>
    </div>
  );
}
