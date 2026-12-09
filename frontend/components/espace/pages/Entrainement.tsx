"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { historiqueSimulation, messageSimulation, resultatSimulation, sessionCourante } from "../../../src/api/analyse";
import {
  ATTRIBUTS, type Attribut, type ChampIndice, type Debrief, type EtatIndice, type HistoriqueSimulation, type Issue,
  type LangueSimulation, type MessageSimulation,
} from "../../../src/api/analyseTypes";
import { Badge, type Ton } from "../Badge";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { Requete, enErreurApi, useRequete } from "../Etats";
import { TexteMasque } from "../Jeton";
import styles from "../espace.module.css";
import { date } from "../format";
import { libelle } from "../libelles";

const LIEN = "{lien_entrainement}";

async function charger() {
  const session = sessionCourante();
  return { session, historique: await historiqueSimulation(session) };
}

export function Entrainement() {
  const requete = useRequete(charger);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Entraînement anti-arnaque" sousTitre="Apprendre à repérer les faux messages" aide={{
        titre: "Comment fonctionne l'entraînement ?",
        etapes: [
          <>Vous recevez un <b>faux message d'arnaque</b>, construit avec ce qu'un escroc sait de vous. Il porte toujours le bandeau « SIMULATION ».</>,
          <>Si vous le <b>signalez</b> : bravo, le niveau monte. Si vous <b>cliquez</b> : le débrief vous montre les pièges et le niveau baisse.</>,
          <>Les organismes sont <b>fictifs</b> (jamais une vraie marque) et le lien du message <b>ne collecte rien</b>.</>,
        ],
      }} />
      <Requete requete={requete} vide={{ titre: "Aucun entraînement pour l'instant" }}>
        {(d) => <Exercice session={d.session} historique={d.historique} />}
      </Requete>
    </div>
  );
}

const ACCES_REFUSE: Record<string, ReactNode> = {
  AGE_NON_VERIFIE: (
    <>
      <p>L'entraînement est réservé aux comptes dont l'âge a été vérifié.</p>
      <Link className={styles.bouton} data-variante="primary" href="/account">Ouvrir mon compte</Link>
    </>
  ),
  CONSENTEMENT_ABSENT: (
    <p>L'entraînement demande votre accord explicite. Il pourra être donné avec le réglage de l'envoi.</p>
  ),
};

const ENTETE_DEBRIEF: Record<Issue, [Ton, string]> = {
  signale: ["low", "Bien joué : vous avez repéré l'arnaque."],
  clique: ["critical", "Vous avez cliqué : c'était un piège."],
  ignore: ["neutral", "Message ignoré."],
};

const ETAT_INDICE: Record<EtatIndice, string> = { repere: "✓ repéré", manque: "✗ manqué", non_evalue: "— non évalué" };

function compte(n: number, issue: Issue): string {
  return `${n} ${libelle("issue", issue).toLowerCase()}${n > 1 ? "s" : ""}`;
}

function Exercice({ session, historique }: { session: string; historique: HistoriqueSimulation }) {
  const [niveau, setNiveau] = useState(historique.niveau);
  const [resultats, setResultats] = useState(historique.resultats);
  const [autorises, setAutorises] = useState<Attribut[]>([]);
  const [lang, setLang] = useState<LangueSimulation>("fr");
  const [message, setMessage] = useState<MessageSimulation | null>(null);
  const [debrief, setDebrief] = useState<(Debrief & { avant: number; apres: number }) | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [occupe, setOccupe] = useState(false);

  async function recevoir() {
    setErreur(null);
    setOccupe(true);
    try {
      const reponse = await messageSimulation(session, lang, ATTRIBUTS.filter((a) => autorises.includes(a)));
      setMessage(reponse.message);
      setNiveau(reponse.niveau);
      setDebrief(null);
    } catch (e) {
      setErreur(enErreurApi(e).message);
    } finally {
      setOccupe(false);
    }
  }

  async function repondre(issue: Issue) {
    if (!message || debrief) return;
    setErreur(null);
    setOccupe(true);
    try {
      const reponse = await resultatSimulation(session, message.id, issue);
      setDebrief({ ...reponse.debrief, avant: niveau, apres: reponse.niveau });
      setNiveau(reponse.niveau);
      setResultats((r) => [...r, { id: message.id, type: message.type, niveau: message.niveau, issue,
        date: new Date().toISOString() }]);
    } catch (e) {
      setErreur(enErreurApi(e).message);
    } finally {
      setOccupe(false);
    }
  }

  const basculer = (a: Attribut) =>
    setAutorises((l) => (l.includes(a) ? l.filter((x) => x !== a) : [...l, a]));
  const refus = !historique.acces.autorise;

  return (
    <>
      <div className={styles.grille} data-colonnes="3">
        <Carte titre="Envoi et consentement">
          <p><Badge ton="brand">Aperçu – aucun message n'est envoyé</Badge></p>
          <p className={styles.discret}>
            L'envoi régulier et votre consentement seront gérés ici par le module d'envoi.
          </p>
        </Carte>
        <Carte titre="Niveau de difficulté">
          <ol className={styles.niveaux} aria-label={`Niveau de difficulté : ${niveau} sur 5`}>
            {[1, 2, 3, 4, 5].map((n) => (
              <li key={n} aria-current={n === niveau ? "step" : undefined}>{n}</li>
            ))}
          </ol>
          <p className={styles.legende}>1 = pièges évidents · 5 = message très crédible</p>
        </Carte>
        <Carte titre="Mes résultats">
          <p className={styles.ligneBoutons}>
            <Badge ton="low">{compte(resultats.filter((r) => r.issue === "signale").length, "signale")}</Badge>
            <Badge ton="critical">{compte(resultats.filter((r) => r.issue === "clique").length, "clique")}</Badge>
            <Badge ton="neutral">{compte(resultats.filter((r) => r.issue === "ignore").length, "ignore")}</Badge>
          </p>
        </Carte>
      </div>

      {refus ? (
        <div className={styles.etat} role="note">
          <p className={styles.etatTitre}>L'entraînement n'est pas disponible pour ce compte</p>
          {ACCES_REFUSE[historique.acces.code ?? ""] ?? <p>L'accès à l'entraînement n'est pas autorisé.</p>}
        </div>
      ) : (
        <div className={styles.grille} data-colonnes="2">
          <Carte titre="Boîte de réception simulée" note={`niveau ${niveau}`}>
            <fieldset className={styles.choixAttributs}>
              <legend>Informations que le message peut utiliser</legend>
              <p className={styles.legende}>
                Rien n'est coché par défaut. Plus vous en autorisez, plus le message ressemble à une vraie arnaque.
              </p>
              <div className={styles.cases}>
                {ATTRIBUTS.map((a) => (
                  <label key={a}>
                    <input type="checkbox" checked={autorises.includes(a)} onChange={() => basculer(a)} />
                    {libelle("attribut", a)}
                  </label>
                ))}
              </div>
              <label className={styles.champLigne}>
                Langue du message
                <select value={lang} onChange={(e) => setLang(e.target.value as LangueSimulation)}>
                  <option value="fr">Français</option>
                  <option value="en">Anglais</option>
                </select>
              </label>
            </fieldset>
            <div className={styles.ligneBoutons}>
              <button type="button" className={styles.bouton} data-variante="primary" disabled={occupe}
                onClick={recevoir}>
                {message ? "Recevoir un autre message" : "Recevoir un message d'entraînement"}
              </button>
            </div>
            {erreur && <p className={styles.alerte} role="alert">{erreur}</p>}
            {message && (
              <>
                <Courriel message={message} debrief={debrief} onClic={() => repondre("clique")} />
                <div className={styles.ligneBoutons}>
                  <button type="button" className={styles.bouton} data-variante="ok" disabled={occupe || debrief !== null}
                    onClick={() => repondre("signale")}>Signaler comme arnaque</button>
                  <button type="button" className={styles.bouton} disabled={occupe || debrief !== null}
                    onClick={() => repondre("ignore")}>Ignorer</button>
                </div>
              </>
            )}
          </Carte>
          <Carte titre="Débrief">
            {debrief ? <ContenuDebrief debrief={debrief} /> : (
              <p className={styles.discret}>Choisissez une action sur le message : le débrief s'affiche immédiatement.</p>
            )}
          </Carte>
        </div>
      )}

      <Carte titre="Historique">
        {resultats.length === 0 ? <p className={styles.discret}>Aucun entraînement pour l'instant</p> : (
          <div className={styles.defilement}>
            <table className={styles.tableau}>
              <thead><tr><th scope="col">Date</th><th scope="col">Type</th><th scope="col">Niveau</th><th scope="col">Résultat</th></tr></thead>
              <tbody>
                {[...resultats].reverse().map((r) => (
                  <tr key={r.id}>
                    <td>{date(r.date)}</td>
                    <td>{libelle("typeSimulation", r.type)}</td>
                    <td>{r.niveau}</td>
                    <td><Badge ton={ENTETE_DEBRIEF[r.issue][0]}>{libelle("issue", r.issue)}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Carte>
    </>
  );
}

type Marque = { debut: number; fin: number; etat: EtatIndice };

/** Texte du message : jetons expliqués, lien d'entraînement en bouton, indices surlignés après le débrief. */
function TexteMarque({ texte, marques, onClic }: { texte: string; marques: Marque[]; onClic?: () => void }) {
  const brut = (morceau: string, cle: string) => morceau.split(LIEN).flatMap((partie, i) => [
    ...(i > 0 ? [
      <button key={`${cle}-lien-${i}`} type="button" className={styles.lienFactice} onClick={onClic}>
        lien du message (entraînement)
      </button>,
    ] : []),
    <TexteMasque key={`${cle}-${i}`} texte={partie} />,
  ]);
  const triees = [...marques].filter((m) => m.fin > m.debut).sort((a, b) => a.debut - b.debut);
  const sortie: ReactNode[] = [];
  let curseur = 0;
  triees.forEach((m, i) => {
    if (m.debut < curseur) return;
    if (m.debut > curseur) sortie.push(...brut(texte.slice(curseur, m.debut), `t${i}`));
    sortie.push(<mark key={`m${i}`} data-etat={m.etat}>{brut(texte.slice(m.debut, m.fin), `m${i}`)}</mark>);
    curseur = m.fin;
  });
  if (curseur < texte.length) sortie.push(...brut(texte.slice(curseur), "fin"));
  return <>{sortie}</>;
}

function Courriel({ message, debrief, onClic }: {
  message: MessageSimulation; debrief: Debrief | null; onClic: () => void;
}) {
  const marques = (champ: ChampIndice): Marque[] =>
    (debrief?.indices ?? []).filter((i) => i.champ === champ).map((i) => ({ debut: i.debut, fin: i.fin, etat: i.etat }));
  return (
    <article className={styles.mail} lang={message.lang} aria-label="Message simulé">
      <div className={styles.mailMeta}>
        <div><b>De</b><span><TexteMarque texte={message.expediteur} marques={marques("sender_display")} />
          {" <"}<TexteMarque texte={message.domaine} marques={marques("sender_domain")} />{">"}</span></div>
        <div><b>Objet</b><span><TexteMarque texte={message.objet} marques={marques("subject")} /></span></div>
      </div>
      <p className={styles.mailBandeau}>{message.bandeau}</p>
      <div className={styles.mailCorps}><TexteMarque texte={message.corps} marques={marques("body")} onClic={onClic} /></div>
      {message.repli !== null && (
        <p className={styles.legende}>Message construit à partir d'un modèle fixe : la génération n'était pas disponible.</p>
      )}
    </article>
  );
}

function ContenuDebrief({ debrief }: { debrief: Debrief & { avant: number; apres: number } }) {
  const [ton, titre] = ENTETE_DEBRIEF[debrief.issue];
  return (
    <div className={styles.debrief}>
      <Badge ton={ton}>{titre}</Badge>
      {debrief.indices.length > 0 && (
        <>
          <p><b>{`Les pièges de ce message (surlignés dans le message) :`}</b></p>
          <ul>
            {debrief.indices.map((i) => (
              <li key={`${i.champ}-${i.debut}`}>{`${ETAT_INDICE[i.etat]} — ${libelle("indice", i.code)}`}</li>
            ))}
          </ul>
        </>
      )}
      <p><b>Que faire dans la vraie vie :</b></p>
      <ul>{debrief.recommandations.map((r) => <li key={r}>{libelle("recommandation", r)}</li>)}</ul>
      <p className={styles.legende}>
        {`Niveau : ${debrief.avant} → ${debrief.apres}. Rien de ce que vous avez fait ici n'a quitté cette page, hormis votre réponse.`}
      </p>
    </div>
  );
}
