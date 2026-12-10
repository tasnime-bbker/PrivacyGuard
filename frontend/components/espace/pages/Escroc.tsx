"use client";

import Link from "next/link";
import { useId, useState, type ReactNode } from "react";
import {
  ErreurApi, fiche as chargerFiche, origines as chargerOrigines, sessionCourante, trouvailles as chargerTrouvailles,
} from "../../../src/api/analyse";
import type { Fiche, Origines, ScenarioAttaque, Trouvaille } from "../../../src/api/analyseTypes";
import { Carte } from "../Carte";
import { InterrupteurMasque, useAffichage } from "../clair/Affichage";
import {
  construireFicheClaire, servicesAvecOrigine, statsRelations, type GroupeFiche, type StatsRelations,
} from "../clair/fiche";
import { EnTetePage } from "../EnTete";
import { Requete, useRequete } from "../Etats";
import { GrapheFiche, liensDeLaFiche } from "../GrapheFiche";
import { Jeton } from "../Jeton";
import { PROTECTION } from "../liege/conseils";
import styles from "../espace.module.css";
import { pluriel } from "../format";
import { libelle } from "../libelles";

type Donnees = { fiche: Fiche | null; trouvailles: Trouvaille[]; origines: Origines | null };

/** Fiche du contrat (null sans confirmation), trouvailles et texte d'origine : tout est
 *  déjà calculé côté serveur sans modèle ; la fiche en clair est assemblée ici. */
async function charger(): Promise<Donnees> {
  const session = sessionCourante();
  const [fiche, trouvailles, origines] = await Promise.all([
    chargerFiche(session).catch((e: unknown) => {
      if (e instanceof ErreurApi && e.code === "AUCUNE_CONFIRMATION") return e;
      throw e;
    }),
    // Facultatifs : sans eux, la fiche du contrat reste montrée (jetons).
    Promise.resolve().then(() => chargerTrouvailles(session)).then((l) => l ?? [], () => [] as Trouvaille[]),
    Promise.resolve().then(() => chargerOrigines(session)).then((o) => o ?? null, () => null),
  ]);
  const donnees = { fiche: fiche instanceof ErreurApi ? null : fiche, trouvailles, origines };
  // Rien de confirmé et rien à montrer en clair : on invite à confirmer.
  if (fiche instanceof ErreurApi && groupesClairs(donnees).length === 0) throw fiche;
  return donnees;
}

function groupesClairs(d: Donnees): GroupeFiche[] {
  return d.origines ? construireFicheClaire(d.trouvailles, d.origines) : [];
}

function ficheVide(d: Donnees): boolean {
  const f = d.fiche;
  const contrat = f ? f.jetons.length + f.attributsSansJeton.length + f.centresInteret.length + f.services.length
    + f.relations.length + f.scenarios.length : 0;
  return contrat === 0 && groupesClairs(d).length === 0 && (d.origines?.relations.length ?? 0) === 0;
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
  const requete = useRequete(charger, ficheVide);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Ce qu'un escroc sait de vous" sousTitre="Votre fiche, vue par un attaquant" aide={{
        titre: "Que faire sur cette page ?",
        etapes: [
          <>Voici ce qu'un escroc pourrait reconstituer sur vous : vos données <b>confirmées</b>, et celles
            probables <b>à confirmer</b>.</>,
          <>Les personnes autour de vous sont <b>comptées, jamais nommées</b>. Les données sensibles (santé, religion,
            opinions…) sont <b>toujours exclues</b>.</>,
          "Cliquez sur un scénario pour voir comment il pourrait être utilisé contre vous.",
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Votre fiche est vide",
        texte: "Les informations trouvées ne permettent de reconstituer aucun élément sur vous.",
      }}>
        {(d) => <ContenuFiche donnees={d} />}
      </Requete>
    </div>
  );
}

/** Moins de 2 éléments reliés : la carte des liens n'apprendrait rien, on ne la montre pas. */
const LIENS_MINIMUM = 2;

function LienConfirmer() {
  return (
    <p className={styles.ligneBoutons}>
      <Link className={styles.bouton} data-variante="primary" href="/espace/donnees">Confirmer mes trouvailles</Link>
    </p>
  );
}

function ContenuFiche({ donnees: d }: { donnees: Donnees }) {
  const f = d.fiche;
  const avecLiens = f !== null && liensDeLaFiche(f).length >= LIENS_MINIMUM;
  const carte = (
    <Carte titre="Votre fiche" note="visible par vous seul">
      <FicheUnique donnees={d} />
      {!avecLiens && (
        <>
          <p className={styles.explication}>
            Votre fiche contient encore peu d'informations confirmées. Confirmez vos trouvailles « c'est moi » pour la
            compléter.
          </p>
          <LienConfirmer />
        </>
      )}
    </Carte>
  );
  return (
    <>
      {avecLiens && f ? (
        <div className={styles.grille} data-colonnes="2">
          {carte}
          <Carte titre="Carte des liens">
            <GrapheFiche fiche={f} />
            <p className={styles.legende}>Au centre : vous. Autour : ce qui est visible, et d'où ça vient.</p>
            <p className={styles.ligneBoutons}>
              <Link className={styles.bouton} data-variante="primary" href="/espace/tableau">
                Ouvrir le tableau d'exposition complet
              </Link>
            </p>
          </Carte>
        </div>
      ) : carte}
      <Carte titre="Ce qu'un attaquant pourrait faire">
        {!f || f.scenarios.length === 0 ? (
          <>
            <p className={styles.explication}>
              Aucun scénario d'attaque ne ressort pour l'instant. Un scénario apparaît quand plusieurs informations
              confirmées se combinent (par exemple votre e-mail et votre employeur). Vérifiez vos trouvailles pour
              que cette analyse soit complète.
            </p>
            <LienConfirmer />
          </>
        ) : <Scenarios scenarios={f.scenarios} />}
      </Carte>
    </>
  );
}

const JETON_DU_GROUPE: Record<string, string> = {
  nom: "<USER_PERSON>", email: "<USER_EMAIL>", telephone: "<USER_PHONE>", pseudo: "<USER_HANDLE>",
};
const IDENTIFIANTS = new Set(Object.keys(JETON_DU_GROUPE));

/** Un groupe de la fiche : chaque valeur, ses sources et le nombre de trouvailles. */
function Groupe({ groupe: g, masque }: { groupe: GroupeFiche; masque: boolean }) {
  return (
    <div data-groupe={g.cle}>
      <dt>{g.titre}</dt>
      {g.entrees.map((e, i) => (
        <dd key={i}>
          {masque
            ? (JETON_DU_GROUPE[g.cle] ? <Jeton valeur={JETON_DU_GROUPE[g.cle]} />
              : <span className={styles.jeton}>{`${g.titre} (masqué)`}</span>)
            : <b>{e.valeur}</b>}
          {e.aConfirmer && <span className={styles.discret}> · à confirmer</span>}
          <span className={styles.sousTexte}>
            {`${pluriel(e.trouvailles, "trouvaille")} · ${e.sources.join(", ")}`}
          </span>
        </dd>
      ))}
    </div>
  );
}

function FicheUnique({ donnees: d }: { donnees: Donnees }) {
  const { masque } = useAffichage();
  const f = d.fiche;
  const groupes = groupesClairs(d);
  const identifiants = groupes.filter((g) => IDENTIFIANTS.has(g.cle));
  const autres = groupes.filter((g) => !IDENTIFIANTS.has(g.cle));
  const services = f ? servicesAvecOrigine(f.attributs, d.trouvailles) : [];
  return (
    <>
      {d.origines && <p className={styles.ligneBoutons}><InterrupteurMasque /></p>}
      <p className={styles.discret}>Identifiants visibles en ligne :</p>
      {identifiants.length > 0 ? (
        <dl className={styles.ficheClaire}>{identifiants.map((g) => <Groupe key={g.cle} groupe={g} masque={masque} />)}</dl>
      ) : f && f.jetons.length > 0 ? (
        <p className={styles.jetons}>{f.jetons.map((j) => <Jeton key={j} valeur={j} />)}</p>
      ) : <p>Aucun.</p>}
      {autres.length > 0 && (
        <dl className={styles.ficheClaire}>{autres.map((g) => <Groupe key={g.cle} groupe={g} masque={masque} />)}</dl>
      )}
      {f && <Puces titre="Autres informations déduites :" elements={f.attributsSansJeton.map((a) => libelle("attribut", a))} />}
      {f && <Puces titre="Centres d'intérêt :" elements={f.centresInteret.map((i) => libelle("interet", i))} />}
      {services.length > 0 ? (
        <div data-groupe="services">
          <p className={styles.discret}>Services utilisés :</p>
          <ul className={styles.puces}>
            {services.map((s) => <li key={s.service}>{`${libelle("service", s.service)} — révélé par ${s.sources.join(", ")}`}</li>)}
          </ul>
        </div>
      ) : f && <Puces titre="Services utilisés :" elements={f.services.map((s) => libelle("service", s))} />}
      <Relations stats={d.origines && d.origines.relations.length > 0 ? statsRelations(d.origines.relations) : null}
        fiche={f} />
      {f && f.trouvaillesEcartees > 0 && (
        <p className={styles.note}>
          {f.trouvaillesEcartees > 1
            ? `${f.trouvaillesEcartees} trouvailles écartées automatiquement car elles touchaient une catégorie sensible.`
            : "1 trouvaille écartée automatiquement car elle touchait une catégorie sensible."}
        </p>
      )}
    </>
  );
}

const CONTEXTES = {
  commentaires: "commentaires sous vos publications",
  mentions: "mentions dans des pages ou groupes",
  textes: "personnes citées dans un texte",
} as const;

/** Les personnes autour de vous : COMPTÉES, jamais nommées (clés opaques du serveur). */
function Relations({ stats, fiche: f }: { stats: StatsRelations | null; fiche: Fiche | null }) {
  if (!stats) {
    if (!f || f.relations.length === 0) return null;
    return (
      <div data-groupe="relations">
        <p className={styles.discret}>Relations visibles (des tiers, comptés sans être montrés) :</p>
        <ul className={styles.liste}>
          {f.relations.map((r) => (
            <li key={r.type}>
              {`${libelle("relation", r.type)} : ${pluriel(r.mentions, "mention")} dans ${pluriel(r.trouvailles, "trouvaille")}`}
            </li>
          ))}
        </ul>
      </div>
    );
  }
  return (
    <div data-groupe="relations">
      <p className={styles.discret}>Personnes visibles autour de vous (comptées, jamais nommées) :</p>
      <p><b>{`${pluriel(stats.personnes, "personne distincte", "personnes distinctes")} apparaissent à côté de vous.`}</b></p>
      <ul className={styles.liste}>
        {stats.groupes.map((g) => (
          <li key={`${g.plateforme}-${g.contexte}`}>
            {`${g.plateforme} — ${CONTEXTES[g.contexte]} : ${pluriel(g.personnes, "personne")} (${pluriel(g.apparitions, "apparition")})`}
          </li>
        ))}
      </ul>
      <p>
        {stats.recurrentes > 0
          ? `${stats.recurrentes} ${stats.recurrentes > 1 ? "reviennent" : "revient"} plusieurs fois ; la plus fréquente apparaît ${stats.maxApparitions} fois.`
          : "Aucune ne revient plusieurs fois."}
      </p>
      <p className={styles.explication}>
        Un contact qui revient souvent est l'identité qu'un escroc emprunterait pour vous écrire : un message pressant
        « de sa part » paraîtrait crédible. En cas de doute, vérifiez auprès de lui par un autre moyen.
      </p>
    </div>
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
