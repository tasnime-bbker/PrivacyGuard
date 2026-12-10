"use client";

import { useEffect } from "react";
import { risque, sessionCourante, trouvailles } from "../../../src/api/analyse";
import type { Evaluation, Trouvaille } from "../../../src/api/analyseTypes";
import { Barre } from "../Barre";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { Requete, useRequete } from "../Etats";
import { Jauge } from "../Jauge";
import styles from "../espace.module.css";
import { date, nomSource, pluriel } from "../format";
import { libelle, libelleCategorie } from "../libelles";
import { marquerRisqueVu } from "../memoire";

async function charger() {
  const session = sessionCourante();
  const [r, t] = await Promise.all([risque(session), trouvailles(session)]);
  return { evaluation: r.evaluation, trouvailles: t };
}

/** Points regroupés par trouvaille, en part du total, du plus lourd au plus léger. */
export function poids(evaluation: Evaluation, liste: Trouvaille[]) {
  const parId = new Map(liste.map((t) => [t.id, t]));
  const totaux = new Map<string, { points: number; type: string }>();
  for (const c of evaluation.contributions) {
    const courant = totaux.get(c.trouvaille) ?? { points: 0, type: c.typeDonnee };
    totaux.set(c.trouvaille, { points: courant.points + c.points, type: courant.type });
  }
  const total = [...totaux.values()].reduce((s, x) => s + x.points, 0);
  return [...totaux.entries()]
    .map(([id, { points, type }]) => {
      const t = parId.get(id);
      return {
        id,
        libelle: t ? `${libelleCategorie(t)} (${nomSource(t)})` : libelle("typeDonnee", type),
        part: total > 0 ? Math.round((points / total) * 100) : 0,
        points,
      };
    })
    .sort((a, b) => b.points - a.points);
}

function notes(e: Evaluation): string[] {
  const n: string[] = [];
  if (e.statut === "partiel") n.push("Score partiel : certaines trouvailles n'ont pas pu être évaluées.");
  if (e.fraicheurInconnue > 0) {
    n.push(`${pluriel(e.fraicheurInconnue, "trouvaille")} sans date : leur fraîcheur est comptée au plus prudent.`);
  }
  if (e.trouvaillesExclues > 0) n.push(`${pluriel(e.trouvaillesExclues, "trouvaille")} ne compte${e.trouvaillesExclues > 1 ? "nt" : ""} pas dans le score.`);
  if (e.sansPersona) n.push("La fiche « ce qu'un escroc sait » n'a pas pu être construite : le score ne s'appuie que sur les trouvailles.");
  return n;
}

export function Risque() {
  const requete = useRequete(charger, (d) => d.evaluation.statut === "vide");
  // Ouvrir cette page termine l'étape « Voir mon risque » du parcours (tableau de bord).
  useEffect(() => {
    try {
      marquerRisqueVu(sessionCourante());
    } catch {
      // pas de session : rien à retenir, la page l'explique déjà
    }
  }, []);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Mon risque" sousTitre="D'où vient votre score d'exposition" aide={{
        titre: "Comment lire ce score ?",
        etapes: [
          <>Chaque donnée trouvée ajoute du risque selon : sa <b>sensibilité</b>, sa <b>visibilité</b>, sa <b>fraîcheur</b> et la certitude que c'est bien vous.</>,
          "Le score global reste entre 0 et 100 : plusieurs petites expositions s'additionnent, sans jamais dépasser 100.",
          <>Le bas de la page montre <b>quelles données pèsent le plus</b> : c'est par elles qu'il faut commencer.</>,
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Aucune donnée ne compte encore dans votre score",
        texte: "Le score se calcule à partir des trouvailles que vous avez confirmées.",
        lien: { href: "/espace/donnees", texte: "Confirmer mes données" },
      }}>
        {({ evaluation: e, trouvailles: t }) => {
          const aSavoir = notes(e);
          return (
            <>
              <div className={styles.grille} data-colonnes="2">
                <Carte titre="Score global" note={`calculé le ${date(e.evalueeLe)}`}>
                  <div className={styles.jaugeBloc}>
                    <Jauge score={e.score} libelle="Score global" />
                    <div>
                      <p className={styles.discret}>Niveaux</p>
                      <p className={styles.legende}>0–24 faible · 25–49 moyen<br />50–74 élevé · 75–100 critique</p>
                    </div>
                  </div>
                </Carte>
                <Carte titre="Par type d'attaque">
                  {e.scenarios.map((s) => (
                    <Barre key={s.scenario} libelle={libelle("scenarioRisque", s.scenario)} valeur={s.score} ton={s.niveau} />
                  ))}
                </Carte>
              </div>
              <Carte titre="Ce qui pèse le plus dans votre score">
                {poids(e, t).map((p) => (
                  <Barre key={p.id} libelle={p.libelle} valeur={p.part} affichage={`${p.part} %`} large />
                ))}
              </Carte>
              {aSavoir.length > 0 && (
                <ul className={styles.notes} aria-label="À savoir sur ce score">
                  {aSavoir.map((n) => <li key={n}>{n}</li>)}
                </ul>
              )}
            </>
          );
        }}
      </Requete>
    </div>
  );
}
