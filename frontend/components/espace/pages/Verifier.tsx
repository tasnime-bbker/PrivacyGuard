"use client";

import { useId, useState, type FormEvent } from "react";
import { analyserMessage, sessionCourante, type ErreurApi } from "../../../src/api/analyse";
import type { DemandeVerification, LangueMessage, Verdict } from "../../../src/api/analyseTypes";
import { Badge } from "../Badge";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { Chargement, ErreurOuEtape, enErreurApi } from "../Etats";
import { Jauge } from "../Jauge";
import styles from "../espace.module.css";
import { nombre } from "../format";
import { libelle } from "../libelles";

const LIMITE = 20000;
const SEUIL = 50;

type Etat =
  | { etat: "attente" }
  | { etat: "chargement" }
  | { etat: "erreur"; erreur: ErreurApi }
  | { etat: "donnees"; verdict: Verdict };

const STATUTS_TEXTE = {
  unavailable: "L'analyse du texte n'était pas disponible : seuls les liens ont été inspectés.",
  refused: "L'analyse du texte a été refusée : le message contient des instructions qui tentent de détourner l'outil.",
} as const;
const STATUTS_LIENS = {
  partial: "Les liens n'ont été inspectés qu'en partie.",
  unavailable: "L'inspection des liens n'était pas disponible.",
} as const;

/** La session courante si elle existe : elle relie le message à vos données exposées. */
function sessionFacultative(): string | undefined {
  try {
    return sessionCourante();
  } catch {
    return undefined;
  }
}

export function Verifier() {
  const [texte, setTexte] = useState("");
  const [lang, setLang] = useState<LangueMessage>("fr");
  const [etat, setEtat] = useState<Etat>({ etat: "attente" });
  const idAide = useId();

  async function analyser(e?: FormEvent) {
    e?.preventDefault();
    if (!texte.trim()) return;
    setEtat({ etat: "chargement" });
    const session = sessionFacultative();
    const demande: DemandeVerification = session === undefined ? { texte, lang } : { texte, lang, sessionId: session };
    try {
      setEtat({ etat: "donnees", verdict: await analyserMessage(demande) });
    } catch (erreur) {
      setEtat({ etat: "erreur", erreur: enErreurApi(erreur) });
    }
  }

  return (
    <div className={styles.page}>
      <EnTetePage titre="Vérifier un message" sousTitre="Analyse d'un message suspect" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          "Collez un message suspect reçu (SMS, e-mail…).",
          <>Cliquez sur <b>Analyser</b> : vous obtenez un score de 0 à 100, les signaux repérés et quoi faire.</>,
          <>Si vous avez <b>déjà cliqué</b>, suivez le parcours « J'ai déjà cliqué ».</>,
        ],
      }} />
      <div className={styles.grille} data-colonnes="2">
        <Carte titre="Message à vérifier">
          <form onSubmit={analyser}>
            <label className={styles.masque} htmlFor={`${idAide}-texte`}>Message à vérifier</label>
            <textarea id={`${idAide}-texte`} className={styles.zoneTexte} value={texte} maxLength={LIMITE}
              aria-describedby={idAide} onChange={(e) => setTexte(e.target.value)} />
            <p id={idAide} className={styles.legende}>
              {`${texte.length} / ${LIMITE} caractères · le texte est masqué avant toute analyse.`}
            </p>
            <div className={styles.ligneBoutons}>
              <label className={styles.champLigne}>
                Langue du message
                <select value={lang} onChange={(e) => setLang(e.target.value as LangueMessage)}>
                  <option value="fr">Français</option>
                  <option value="en">Anglais</option>
                  <option value="ar">Arabe</option>
                </select>
              </label>
              <button type="submit" className={styles.bouton} data-variante="primary"
                disabled={!texte.trim() || etat.etat === "chargement"}>Analyser</button>
            </div>
          </form>
        </Carte>
        <Carte titre="Verdict">
          {etat.etat === "attente" && <p className={styles.discret}>Le résultat apparaîtra ici.</p>}
          {etat.etat === "chargement" && <Chargement texte="Analyse du message…" />}
          {etat.etat === "erreur" && <ErreurOuEtape erreur={etat.erreur} onReessayer={() => analyser()} />}
          {etat.etat === "donnees" && <ContenuVerdict verdict={etat.verdict} />}
        </Carte>
      </div>
    </div>
  );
}

function ContenuVerdict({ verdict: v }: { verdict: Verdict }) {
  const suspect = v.score >= SEUIL;
  const limites: string[] = [];
  if (v.statutLinguistique !== "ok") limites.push(STATUTS_TEXTE[v.statutLinguistique]);
  if (v.statutTechnique !== "ok") limites.push(STATUTS_LIENS[v.statutTechnique]);
  return (
    <div className={styles.verdict}>
      <div className={styles.jaugeBloc}>
        <Jauge score={v.score} libelle="Score du message" />
        <div>
          <Badge ton={suspect ? v.niveau : "low"}>{suspect ? "Probable arnaque" : "Peu suspect"}</Badge>
          <p className={styles.legende}>{`Score de 0 à 100 · seuil d'alerte : ${SEUIL}`}</p>
        </div>
      </div>
      {limites.map((l) => <p key={l} className={styles.bandeau} role="note">{l}</p>)}
      <h3>Signaux repérés</h3>
      {v.signaux.length === 0 ? <p className={styles.discret}>Aucun signal repéré.</p> : (
        <ul className={styles.signaux} aria-label="Signaux repérés">
          {v.signaux.map((s) => (
            <li key={s.nom}>
              <span><span>{libelle("signal", s.nom)}</span><span className={styles.sousTexte}>{s.explication}</span></span>
              <b>{`+${nombre(s.points)}`}</b>
            </li>
          ))}
        </ul>
      )}
      {v.exposition.length > 0 && (
        <>
          <h3>Ce que l'expéditeur semble savoir de vous</h3>
          <ul className={styles.liste}>
            {v.exposition.map((x) => (
              <li key={`${x.trouvaille}-${x.typeDonnee}`}>
                {`${libelle("categorie", x.categorie)} · ${libelle("typeDonnee", x.typeDonnee)} — présent dans vos données exposées`}
              </li>
            ))}
          </ul>
        </>
      )}
      <h3>Quoi faire</h3>
      <ul className={styles.liste}>{v.recommandations.map((r) => <li key={r}>{libelle("recommandation", r)}</li>)}</ul>
      {v.dejaClique.length > 0 && (
        <details className={styles.dejaClique}>
          <summary>J'ai déjà cliqué…</summary>
          <ol>{v.dejaClique.map((r) => <li key={r}>{libelle("recommandation", r)}</li>)}</ol>
        </details>
      )}
    </div>
  );
}
