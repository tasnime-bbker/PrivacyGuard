"use client";

import { useId, useState, type ReactNode } from "react";
import { fiche as chargerFiche, sessionCourante } from "../../../src/api/analyse";
import type { Fiche, ScenarioAttaque } from "../../../src/api/analyseTypes";
import { Carte } from "../Carte";
import { EnTetePage } from "../EnTete";
import { Requete, useRequete } from "../Etats";
import { GrapheFiche } from "../GrapheFiche";
import { Jeton } from "../Jeton";
import styles from "../espace.module.css";
import { pluriel } from "../format";
import { libelle } from "../libelles";

/** Conseils fixes, par scénario : ce que la personne peut faire elle-même. */
const PROTECTION: Record<ScenarioAttaque, string> = {
  usurpation_identite: "Rendez vos profils privés et signalez tout faux compte à votre nom.",
  hameconnage_cible: "Méfiez-vous des messages qui vous connaissent trop bien et entraînez-vous à les repérer.",
  reinitialisation_compte: "Utilisez un mot de passe différent par compte et activez la double authentification.",
  harcelement: "Limitez ce qui est public, bloquez et signalez les comptes qui vous importunent.",
};

function ficheVide(f: Fiche): boolean {
  return f.jetons.length + f.attributsSansJeton.length + f.centresInteret.length + f.services.length
    + f.relations.length + f.scenarios.length === 0;
}

function Puces({ titre, elements }: { titre: string; elements: string[] }) {
  if (elements.length === 0) return null;
  return (
    <>
      <p className={styles.discret}>{titre}</p>
      <ul className={styles.puces}>{elements.map((e) => <li key={e}>{e}</li>)}</ul>
    </>
  );
}

export function Escroc() {
  const requete = useRequete(() => chargerFiche(sessionCourante()), ficheVide);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Ce qu'un escroc sait de vous" sousTitre="Votre fiche, vue par un attaquant" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          <>Voici ce qu'un escroc pourrait reconstituer sur vous <b>à partir de vos données confirmées</b>.</>,
          <>Les données sensibles (santé, religion, opinions…) sont <b>toujours exclues</b>.</>,
          "Cliquez sur un scénario pour voir comment il pourrait être utilisé contre vous.",
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Votre fiche est vide",
        texte: "Les informations confirmées ne permettent de reconstituer aucun élément sur vous.",
      }}>
        {(f) => <ContenuFiche fiche={f} />}
      </Requete>
    </div>
  );
}

function ContenuFiche({ fiche: f }: { fiche: Fiche }) {
  return (
    <>
      <div className={styles.grille} data-colonnes="2">
        <Carte titre="Votre fiche (vue masquée)">
          <p className={styles.discret}>Identifiants visibles en ligne :</p>
          {f.jetons.length === 0
            ? <p>Aucun.</p>
            : <p className={styles.jetons}>{f.jetons.map((j) => <Jeton key={j} valeur={j} />)}</p>}
          <Puces titre="Autres informations déduites :" elements={f.attributsSansJeton.map((a) => libelle("attribut", a))} />
          <Puces titre="Centres d'intérêt :" elements={f.centresInteret.map((i) => libelle("interet", i))} />
          <Puces titre="Services utilisés :" elements={f.services.map((s) => libelle("service", s))} />
          {f.relations.length > 0 && (
            <>
              <p className={styles.discret}>Relations visibles (des tiers, comptés sans être montrés) :</p>
              <ul className={styles.liste}>
                {f.relations.map((r) => (
                  <li key={r.type}>
                    {`${libelle("relation", r.type)} : ${pluriel(r.mentions, "mention")} dans ${pluriel(r.trouvailles, "trouvaille")}`}
                  </li>
                ))}
              </ul>
            </>
          )}
          {f.trouvaillesEcartees > 0 && (
            <p className={styles.note}>
              {f.trouvaillesEcartees > 1
                ? `${f.trouvaillesEcartees} trouvailles écartées automatiquement car elles touchaient une catégorie sensible.`
                : "1 trouvaille écartée automatiquement car elle touchait une catégorie sensible."}
            </p>
          )}
        </Carte>
        <Carte titre="Carte des liens">
          <GrapheFiche fiche={f} />
          <p className={styles.legende}>Au centre : vous. Autour : ce qui est visible, et d'où ça vient.</p>
        </Carte>
      </div>
      <Carte titre="Ce qu'un attaquant pourrait faire">
        {f.scenarios.length === 0
          ? <p className={styles.discret}>Aucun scénario d'attaque ne ressort de votre fiche.</p>
          : <Scenarios scenarios={f.scenarios} />}
      </Carte>
    </>
  );
}

function Scenarios({ scenarios }: { scenarios: Fiche["scenarios"] }) {
  const [ouvert, setOuvert] = useState<ScenarioAttaque | null>(null);
  const idDetail = useId();
  const choisi = scenarios.find((s) => s.code === ouvert);
  let detail: ReactNode = null;
  if (choisi) {
    detail = (
      <div id={idDetail} className={styles.aide}>
        <p><b>{libelle("scenarioAttaque", choisi.code)}</b></p>
        <p>{choisi.explication}</p>
        <p>{`Informations utilisées : ${choisi.types.map((t) => libelle("attribut", t)).join(", ")}`}</p>
        <p><b>Comment vous protéger :</b> {PROTECTION[choisi.code]}</p>
      </div>
    );
  }
  return (
    <>
      <div className={styles.grille} data-colonnes="3">
        {scenarios.map((s) => (
          <button key={s.code} type="button" className={styles.choix} aria-expanded={ouvert === s.code}
            aria-controls={ouvert === s.code ? idDetail : undefined}
            onClick={() => setOuvert(ouvert === s.code ? null : s.code)}>
            <b>{libelle("scenarioAttaque", s.code)}</b>
            <span className={styles.discret}>{ouvert === s.code ? "Cliquer pour refermer" : "Cliquer pour comprendre"}</span>
          </button>
        ))}
      </div>
      {detail}
    </>
  );
}
