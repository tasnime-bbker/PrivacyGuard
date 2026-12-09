"use client";

import { useEffect, useState } from "react";
import { actionFaite, risque, sessionCourante, simuler, trouvailles } from "../../../src/api/analyse";
import type { Action, Evaluation, Risque, Trouvaille } from "../../../src/api/analyseTypes";
import { Badge } from "../Badge";
import { Barre } from "../Barre";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { Requete, enErreurApi, useRequete } from "../Etats";
import styles from "../espace.module.css";
import { nombre, nomSite } from "../format";
import { libelle } from "../libelles";

async function charger() {
  const session = sessionCourante();
  const [r, t] = await Promise.all([risque(session), trouvailles(session)]);
  return { session, risque: r, trouvailles: t };
}

export function Actions() {
  const requete = useRequete(charger,
    (d) => d.risque.evaluation.actions.length === 0 && d.risque.actionsFaites.length === 0);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Plan d'action" sousTitre="Réduire votre exposition, étape par étape" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          <>Les actions sont <b>triées par efficacité</b> : la première fait baisser le score le plus.</>,
          <>Cliquez sur <b>« Simuler »</b> pour voir l'effet sur le score avant de la faire.</>,
          <>Cliquez sur <b>« Fait »</b> quand c'est terminé : le score est recalculé.</>,
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Aucune action à proposer",
        texte: "Aucune de vos données confirmées n'appelle d'action pour l'instant.",
      }}>
        {(d) => <Plan session={d.session} initial={d.risque} trouvailles={d.trouvailles} />}
      </Requete>
    </div>
  );
}

function Plan({ session, initial, trouvailles: liste }: { session: string; initial: Risque; trouvailles: Trouvaille[] }) {
  const [r, setR] = useState(initial);
  const [apres, setApres] = useState<Evaluation | null>(null);
  const [annonce, setAnnonce] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [occupe, setOccupe] = useState(false);
  const domaines = new Map(liste.map((t) => [t.id, nomSite(t.domaine)]));
  const actions = [...r.evaluation.actions].sort((a, b) => a.rang - b.rang);
  const score = r.evaluation.score;
  const sources = (a: Action) => [...new Set(a.trouvailles.map((id) => domaines.get(id)).filter(Boolean))].join(", ");

  const rangs = actions.map((a) => a.rang).join(",");
  useEffect(() => {
    if (rangs === "") { setApres(r.evaluation); return; }
    let actif = true;
    setApres(null);
    simuler(session, rangs.split(",").map(Number)).then(
      (e) => { if (actif) setApres(e); },
      () => { if (actif) setApres(null); },
    );
    return () => { actif = false; };
  }, [session, rangs, r.evaluation]);

  async function essayer(a: Action) {
    setErreur(null);
    try {
      const e = await simuler(session, [a.rang]);
      setAnnonce(`Simulation : « ${libelle("action", a.code)} » ferait passer le score de ${score} à ${e.score}.`);
    } catch (e) {
      setErreur(enErreurApi(e).message);
    }
  }

  async function faire(a: Action) {
    setErreur(null);
    setOccupe(true);
    try {
      const suivant = await actionFaite(session, a.rang);
      setR(suivant);
      setAnnonce(`Score recalculé : ${suivant.evaluation.score}.`);
    } catch (e) {
      setErreur(enErreurApi(e).message);
    } finally {
      setOccupe(false);
    }
  }

  return (
    <div className={styles.grille} data-colonnes="2">
      <Carte titre="Actions recommandées">
        {actions.length === 0
          ? <p className={styles.discret}>Toutes les actions proposées sont faites.</p>
          : (
            <div className={styles.defilement}>
              <table className={styles.tableau}>
                <thead>
                  <tr><th scope="col">Action</th><th scope="col">Effort</th><th scope="col">Gain</th><th scope="col"><span className={styles.masque}>Choix</span></th></tr>
                </thead>
                <tbody>
                  {actions.map((a) => {
                    const nom = libelle("action", a.code);
                    return (
                      <tr key={a.rang}>
                        <td><span>{nom}</span>{sources(a) && <span className={styles.sousTexte}>{sources(a)}</span>}</td>
                        <td><Badge ton="neutral">{libelle("effort", a.effort)}</Badge></td>
                        <td><b className={styles.gain}>{`−${nombre(a.gain)}`}</b></td>
                        <td>
                          <div className={styles.ligneBoutons}>
                            <button type="button" className={styles.bouton} aria-label={`Simuler : ${nom}`}
                              onClick={() => essayer(a)}>Simuler</button>
                            <button type="button" className={styles.bouton} data-variante="primary" disabled={occupe}
                              aria-label={`Fait : ${nom}`} onClick={() => faire(a)}>Fait</button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        {erreur && <p className={styles.alerte} role="alert">{erreur}</p>}
        {r.actionsFaites.length > 0 && (
          <>
            <p className={styles.discret}>Déjà fait :</p>
            <ul className={styles.liste} aria-label="Actions faites">
              {r.actionsFaites.map((a) => (
                <li key={`${a.rang}-${a.code}`}>{`✓ ${libelle("action", a.code)}${sources(a) ? ` (${sources(a)})` : ""}`}</li>
              ))}
            </ul>
          </>
        )}
      </Carte>
      <Carte titre="Score avant / après">
        <Barre libelle="Aujourd'hui" valeur={score} ton={r.evaluation.niveau}
          affichage={`${score} ${libelle("niveau", r.evaluation.niveau).toLowerCase()}`} large />
        {apres
          ? <Barre libelle="Si tout est fait" valeur={apres.score} ton={apres.niveau}
            affichage={`${apres.score} ${libelle("niveau", apres.niveau).toLowerCase()}`} large />
          : <p className={styles.discret}>Calcul du score si tout est fait…</p>}
        <p className={styles.annonce} role="status" aria-live="polite">{annonce}</p>
      </Carte>
    </div>
  );
}
