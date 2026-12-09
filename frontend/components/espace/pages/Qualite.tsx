"use client";

import { useId, useState } from "react";
import { evaluations, texteEvaluation } from "../../../src/api/analyse";
import type { Critere, Rapport } from "../../../src/api/analyseTypes";
import { Badge } from "../Badge";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { Requete, enErreurApi, useRequete } from "../Etats";
import { Markdown } from "../Markdown";
import styles from "../espace.module.css";
import { date, nombre } from "../format";

const COMPARAISONS = { ">=": "≥", "<=": "≤", "==": "=" } as const;

function valeur(v: number | null, unite: Critere["unite"]): string {
  if (v === null) return "Non mesuré";
  switch (unite) {
    case "%": return `${nombre(v)} %`;
    case "s": return `${nombre(v)} s`;
    case "booleen": return v ? "Oui" : "Non";
    default: return nombre(v);
  }
}

const sansObjectif = (c: Critere) => c.objectif === null || c.comparaison === null;

function objectif(c: Critere): string {
  if (c.objectif === null || c.comparaison === null) return "Pas d'objectif fixé";
  return `${COMPARAISONS[c.comparaison]} ${valeur(c.objectif, c.unite)}`;
}

/** État d'un critère, en toutes lettres : jamais « en attente » ni tiret. */
function EtatCritere({ critere: c }: { critere: Critere }) {
  if (c.atteint === true) return <Badge ton="low">Atteint</Badge>;
  if (c.atteint === false) return <Badge ton="high">Non atteint</Badge>;
  if (c.valeur === null) return <Badge ton="neutral">Pas encore mesuré</Badge>;
  if (sansObjectif(c)) return <Badge ton="brand">Indicateur suivi</Badge>;
  return <Badge ton="neutral">Non évalué</Badge>;
}

/** Les 3 chiffres clés de la page, calculés sur tous les rapports. */
function Resume({ rapports }: { rapports: Rapport[] }) {
  const criteres = rapports.flatMap((r) => r.criteres);
  const evalues = criteres.filter((c) => c.atteint !== null);
  const atteints = evalues.filter((c) => c.atteint).length;
  const nonMesures = criteres.filter((c) => c.valeur === null).length;
  return (
    <Carte titre="En résumé">
      <div className={styles.chiffresCles}>
        <p><b>{rapports.length}</b><span>{rapports.length > 1 ? "rapports de mesure" : "rapport de mesure"}</span></p>
        <p><b>{`${atteints} / ${evalues.length}`}</b><span>objectifs atteints parmi les critères mesurés</span></p>
        <p><b>{nonMesures}</b><span>{nonMesures > 1 ? "critères pas encore mesurés" : "critère pas encore mesuré"}</span></p>
      </div>
    </Carte>
  );
}

export function Qualite() {
  const requete = useRequete(evaluations, (r) => r.length === 0);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Qualité et preuves" sousTitre="Mesures de fiabilité de chaque partie" aide={{
        titre: "À quoi sert cette page ?",
        etapes: [
          <>Elle montre les <b>mesures de qualité</b> de chaque partie, avec des objectifs fixés <b>avant</b> chaque test.</>,
          "Chaque chiffre vient d'un rapport de mesure reproductible : même commande, mêmes données fictives, même résultat.",
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Aucune mesure publiée pour l'instant",
        texte: "Les rapports apparaîtront ici dès qu'une mesure aura été exécutée et publiée.",
      }}>
        {(rapports) => (
          <>
            <Resume rapports={rapports} />
            <div className={styles.grille} data-colonnes="1">
              {rapports.map((r) => <CarteRapport key={r.id} rapport={r} />)}
            </div>
          </>
        )}
      </Requete>
    </div>
  );
}

type Texte = { etat: "ferme" } | { etat: "chargement" } | { etat: "erreur"; message: string } | { etat: "ouvert"; texte: string };

function CarteRapport({ rapport: r }: { rapport: Rapport }) {
  const [texte, setTexte] = useState<Texte>({ etat: "ferme" });
  const [ouvert, setOuvert] = useState(false);
  const id = useId();

  async function basculer() {
    if (ouvert) { setOuvert(false); return; }
    setOuvert(true);
    if (texte.etat === "ouvert") return;
    setTexte({ etat: "chargement" });
    try {
      setTexte({ etat: "ouvert", texte: (await texteEvaluation(r.id)).texte });
    } catch (e) {
      setTexte({ etat: "erreur", message: enErreurApi(e).message });
    }
  }

  return (
    <Carte titre={r.titre} note={r.date ? `mesuré le ${date(r.date)}` : "date inconnue"}>
      {r.criteres.length === 0 ? <p className={styles.discret}>Aucun critère dans ce rapport.</p> : (
        <div className={styles.defilement}>
          <table className={styles.tableau}>
            <thead>
              <tr><th scope="col">Critère</th><th scope="col">Mesure</th><th scope="col">Objectif</th><th scope="col">État</th></tr>
            </thead>
            <tbody>
              {r.criteres.map((c) => (
                <tr key={c.libelle}>
                  <td>{c.libelle}</td>
                  <td>{valeur(c.valeur, c.unite)}</td>
                  <td><span className={styles.sansCoupure}>{objectif(c)}</span></td>
                  <td><EtatCritere critere={c} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className={styles.ligneBoutons}>
        <button type="button" className={styles.bouton} aria-expanded={ouvert} aria-controls={id} onClick={basculer}>
          Lire le rapport
        </button>
      </div>
      <div id={id} hidden={!ouvert}>
        {texte.etat === "chargement" && <p className={styles.discret}>Chargement du rapport…</p>}
        {texte.etat === "erreur" && <p className={styles.alerte} role="alert">{texte.message}</p>}
        {texte.etat === "ouvert" && <div className={styles.rapportTexte}><Markdown texte={texte.texte} niveauTitre={3} /></div>}
      </div>
    </Carte>
  );
}
