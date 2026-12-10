"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErreurApi, decider, etatAnalyse, lancerAnalyse, risque, sessionCourante, trouvailles } from "../../../src/api/analyse";
import type { Bilan, Decision, EtatAnalyse, Evaluation, Trouvaille } from "../../../src/api/analyseTypes";
import { Badge, BadgeNiveau } from "../Badge";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { ErreurOuEtape, Requete, Vide, enErreurApi, useRequete } from "../Etats";
import { BarreAffichage, FournisseurOrigines, TexteTrouvaille } from "../clair/Affichage";
import styles from "../espace.module.css";
import { nombre, nomSource, pluriel, pourcent } from "../format";
import { libelle, libelleCategorie } from "../libelles";

/** Intervalle de suivi d'une analyse en cours. */
const SUIVI_MS = 2000;
const VIDE = "L'analyse n'a relevé aucune information vous concernant dans les résultats de la collecte.";
const NOM_SEUL = "Seul le nom correspond : ce peut être un homonyme. Est-ce vous ?";
const HOMONYME = "Homonyme probable : seul le nom correspond, sur un annuaire ou un agrégateur.";

async function charger() {
  const session = sessionCourante();
  const etat = await etatAnalyse(session);
  const liste = etat.etat === "terminee" ? await trouvailles(session) : [];
  return { session, etat, liste };
}

export function Donnees() {
  // Une analyse terminée sans trouvaille est expliquée par `Suivi`, à partir du bilan.
  const requete = useRequete(charger);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Mes données exposées" sousTitre="Ce qui a été trouvé en ligne à votre sujet" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          "Chaque ligne est une information vous concernant trouvée en ligne.",
          <><b>À vérifier</b> : confirmez si c'est bien vous (ou non) — cela affine le score.</>,
          <>Les textes sont affichés <b>pour vous seul</b>, vos données surlignées. Ils sont toujours <b>masqués</b> avant
            d'être envoyés au modèle d'IA : « Afficher masqué » montre ce qu'il reçoit.</>,
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Aucune information trouvée",
        texte: VIDE,
      }}>
        {(d) => <Suivi session={d.session} etatInitial={d.etat} listeInitiale={d.liste} />}
      </Requete>
    </div>
  );
}

/** Lancement et suivi de l'analyse ; le tableau quand elle est terminée. */
function Suivi({ session, etatInitial, listeInitiale }: {
  session: string; etatInitial: EtatAnalyse; listeInitiale: Trouvaille[];
}) {
  const [etat, setEtat] = useState(etatInitial);
  const [liste, setListe] = useState(listeInitiale);
  const [erreur, setErreur] = useState<ErreurApi | null>(null);

  /** Nouvel état reçu : à la fin de l'analyse, les trouvailles sont chargées avant d'être montrées. */
  const avancer = useCallback(async (suivant: EtatAnalyse) => {
    if (suivant.etat === "terminee") setListe(await trouvailles(session));
    setEtat(suivant);
  }, [session]);

  useEffect(() => {
    if (etat.etat !== "en_cours") return;
    let actif = true;
    const minuteur = setTimeout(() => {
      etatAnalyse(session)
        .then((suivant) => (actif ? avancer(suivant) : undefined))
        .catch((e: unknown) => { if (actif) setErreur(enErreurApi(e)); });
    }, SUIVI_MS);
    return () => { actif = false; clearTimeout(minuteur); };
  }, [etat, session, avancer]);

  const lancer = useCallback(() => {
    setErreur(null);
    lancerAnalyse(session)
      .then(avancer)
      .catch((e: unknown) => setErreur(enErreurApi(e)));
  }, [session, avancer]);

  if (erreur) return <ErreurOuEtape erreur={erreur} onReessayer={lancer} />;

  switch (etat.etat) {
    case "non_lancee":
      return (
        <div className={styles.etat} data-etat="vide">
          <p className={styles.etatTitre}>Vos résultats ne sont pas encore analysés</p>
          <p>L'analyse masque d'abord vos données, puis classe chaque trouvaille et estime si elle vous concerne.</p>
          <button type="button" className={styles.bouton} data-variante="primary" onClick={lancer}>
            Analyser mes résultats
          </button>
        </div>
      );
    case "en_cours":
      return (
        <div className={styles.etat}>
          <p className={styles.etatTitre}>Analyse en cours…</p>
          <div className={styles.progression} role="progressbar" aria-label="Avancement de l'analyse"
            aria-valuemin={0} aria-valuemax={etat.total || undefined} aria-valuenow={etat.total ? etat.faits : undefined}>
            <span style={{ width: etat.total ? `${(etat.faits / etat.total) * 100}%` : "30%" }} />
          </div>
          <p>{etat.total ? `${etat.faits} sur ${etat.total} résultats analysés.` : "Préparation…"}</p>
        </div>
      );
    case "echouee":
      return (
        <div className={styles.etat} data-etat="erreur" role="alert">
          <p className={styles.etatTitre}>L'analyse a échoué</p>
          <p>Aucune donnée n'a été gardée en clair. Vous pouvez la relancer.</p>
          <button type="button" className={styles.bouton} onClick={lancer}>Relancer l'analyse</button>
        </div>
      );
    case "terminee":
      return liste.length === 0
        ? <AnalyseVide bilan={etat.bilan} />
        : <FournisseurOrigines><Tableau session={session} initiales={liste} classement={etat.classement} /></FournisseurOrigines>;
  }
}

/** Pourquoi l'analyse n'a rien trouvé, d'après le bilan (comptes seulement). */
function AnalyseVide({ bilan }: { bilan?: Bilan }) {
  const titre = "Aucune information trouvée";
  if (!bilan) return <Vide titre={titre} texte={VIDE} />;
  if (bilan.captures === 0) return <Vide titre={titre} texte="La collecte n'a renvoyé aucun résultat à analyser." />;
  const un = (n: number, singulier: string, pluriel: string) => `${n} ${n > 1 ? pluriel : singulier}`;
  const raisons = [
    bilan.ecarteesIdentite > 0 && (bilan.ecarteesIdentite > 1
      ? `${bilan.ecarteesIdentite} écartés : ils ne mentionnent ni votre nom ni vos autres données.`
      : "1 écarté : il ne mentionne ni votre nom ni vos autres données."),
    bilan.sansDonneeUtilisateur > 0
      && `${un(bilan.sansDonneeUtilisateur, "sans aucune de vos données une fois vérifié", "sans aucune de vos données une fois vérifiés")}.`,
    bilan.bloquees > 0
      && `${un(bilan.bloquees, "bloqué", "bloqués")} par sécurité : le masquage n'était pas complet, rien n'a été envoyé.`,
    bilan.vides > 0 && `${bilan.vides} sans texte à analyser.`,
  ].filter((r): r is string => typeof r === "string");
  return (
    <Vide titre={titre}
      texte={`Sur ${un(bilan.captures, "résultat", "résultats")} de la collecte, aucun n'a donné d'information vous concernant :`}
      action={raisons.length > 0 && <ul className={styles.liste}>{raisons.map((r) => <li key={r}>{r}</li>)}</ul>} />
  );
}

const BANDEAUX = {
  degrade: "Classement dégradé : le modèle d'IA n'était pas disponible. Les catégories viennent de règles simples ; vérifiez-les avec attention.",
  partiel: "Classement partiel : certaines trouvailles n'ont pas pu être classées par le modèle d'IA.",
} as const;

function Probabilite({ valeur }: { valeur: number }) {
  const pct = pourcent(valeur);
  return (
    <span className={styles.probabilite}>
      <span className={styles.barre} role="meter" aria-label="Probabilité que ce soit vous" aria-valuemin={0}
        aria-valuemax={100} aria-valuenow={pct} aria-valuetext={`${pct} %`}>
        <span className={styles.barreRemplie} style={{ width: `${pct}%` }} />
      </span>
      <span aria-hidden="true">{pct} %</span>
    </span>
  );
}

/** Score courant, en haut de la page ; devient le message principal quand tout est vérifié. */
function BlocScore({ evaluation: e, toutVerifie }: { evaluation: Evaluation; toutVerifie: boolean }) {
  return (
    <div className={styles.blocScore} data-principal={toutVerifie || undefined}>
      <Carte titre={toutVerifie ? "Tout est vérifié — voici votre risque" : "Votre score"}>
        <p className={styles.scoreLigne}>{`Votre score : ${nombre(e.score)} / 100 (${libelle("niveau", e.niveau)})`}</p>
        <p className={styles.discret}>
          {toutVerifie
            ? "Toutes vos décisions sont prises en compte : voyez maintenant d'où vient ce score et comment le faire baisser."
            : "Il est recalculé après chaque « C'est moi » ou « Pas moi »."}
        </p>
        <p className={styles.ligneBoutons}>
          <Link className={styles.bouton} data-variante="primary" data-taille={toutVerifie ? "grand" : undefined}
            href="/espace/risque">Voir mon risque</Link>
        </p>
      </Carte>
    </div>
  );
}

function Tableau({ session, initiales, classement }: {
  session: string; initiales: Trouvaille[]; classement: EtatAnalyse["classement"];
}) {
  const [liste, setListe] = useState(initiales);
  const [annonce, setAnnonce] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [occupee, setOccupee] = useState<string | null>(null);
  const [score, setScore] = useState<Evaluation | null>(null);

  /** Recharge le score ; s'il est indisponible, le bloc n'est simplement pas montré. */
  const chargerScore = useCallback(async () => {
    try {
      const r = await risque(session);
      setScore(r ? r.evaluation : null);
    } catch {
      setScore(null);
    }
  }, [session]);

  useEffect(() => { void chargerScore(); }, [chargerScore]);

  async function choisir(t: Trouvaille, decision: Decision) {
    setOccupee(t.id);
    setErreur(null);
    try {
      const mise = await decider(session, t.id, decision);
      setListe((l) => l.map((x) => (x.id === mise.id ? mise : x)));
      await chargerScore();
      setAnnonce(decision === "moi" ? "Confirmé : le score sera recalculé."
        : t.nomSeul ? "Homonyme : trouvaille retirée, elle ne compte nulle part."
          : "Écarté : ne compte plus dans le score.");
    } catch (e) {
      setErreur(enErreurApi(e).message);
    } finally {
      setOccupee(null);
    }
  }

  // Une trouvaille « nom seul » refusée est celle d'un homonyme : elle n'est plus montrée.
  // Les trouvailles à vérifier passent en tête (ordre stable dans chaque groupe).
  const aDecider = (t: Trouvaille) => t.statut === "new" || t.statut === "to_review";
  const visibles = liste.filter((t) => !(t.nomSeul && t.statut === "rejected"))
    .map((t, i) => ({ t, i }))
    .sort((a, b) => Number(aDecider(b.t)) - Number(aDecider(a.t)) || a.i - b.i)
    .map(({ t }) => t);
  const aVerifier = visibles.filter(aDecider).length;

  return (
    <>
      {score && <BlocScore evaluation={score} toutVerifie={aVerifier === 0} />}
      {classement && classement !== "ok" && <p className={styles.bandeau} role="note">{BANDEAUX[classement]}</p>}
      <Carte titre="Informations trouvées" note={pluriel(visibles.length, "élément")}>
        <p className={styles.compteur} data-reste={aVerifier > 0 || undefined}>
          {aVerifier > 0 ? `${aVerifier} à vérifier` : "Tout est vérifié"}
        </p>
        {aVerifier > 0 && (
          <p className={styles.discret}>Les informations à vérifier sont en haut : dites si c'est bien vous.</p>
        )}
        <BarreAffichage />
        <div className={styles.defilement}>
          <table className={styles.tableau}>
            <thead>
              <tr>
                <th scope="col">Source</th><th scope="col">Extrait</th><th scope="col">Catégorie</th>
                <th scope="col">Gravité</th><th scope="col">Probabilité que ce soit vous</th><th scope="col">Statut</th>
              </tr>
            </thead>
            <tbody>
              {visibles.map((t) => {
                const enAttente = aDecider(t);
                const occupe = occupee === t.id;
                return (
                  <tr key={t.id} data-a-verifier={enAttente || undefined}>
                    <td>
                      <span>{nomSource(t)}</span>
                      <span className={styles.sousTexte}>
                        {t.agent && nomSource(t) !== t.agent ? `${t.agent} · ` : ""}{libelle("mode", t.mode)}
                      </span>
                    </td>
                    <td>
                      <TexteTrouvaille id={t.id} extrait={t.extrait} />
                      {t.homonymeProbable && enAttente && <span className={styles.sousTexte}>{HOMONYME}</span>}
                      {t.nomSeul && !t.homonymeProbable && enAttente && <span className={styles.sousTexte}>{NOM_SEUL}</span>}
                    </td>
                    <td>
                      {libelleCategorie(t)}
                      {t.homonymeProbable && <span className={styles.sousTexte}><Badge ton="neutral">Homonyme probable</Badge></span>}
                    </td>
                    <td><BadgeNiveau niveau={t.gravite} /></td>
                    <td><Probabilite valeur={t.probabilite} /></td>
                    <td>
                      <div className={styles.ligneBoutons}>
                        <Badge ton={t.statut === "confirmed" ? "low" : enAttente ? "brand" : "neutral"}>
                          {libelle("statutTrouvaille", t.statut)}
                        </Badge>
                        {(enAttente || t.statut === "rejected") && (
                          <button type="button" className={styles.bouton} data-variante={enAttente ? "ok" : undefined}
                            disabled={occupe} onClick={() => choisir(t, "moi")}>C'est moi</button>
                        )}
                        {(enAttente || t.statut === "confirmed") && (
                          <button type="button" className={styles.bouton} data-variante={enAttente ? "non" : undefined} disabled={occupe}
                            onClick={() => choisir(t, "pas_moi")}>Pas moi</button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {erreur && <p className={styles.alerte} role="alert">{erreur}</p>}
        <p className={styles.annonce} role="status" aria-live="polite">{annonce}</p>
      </Carte>
    </>
  );
}
