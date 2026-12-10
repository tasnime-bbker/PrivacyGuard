"use client";

import { ErreurApi, fiche, risque, sessionCourante, trouvailles } from "../../../src/api/analyse";
import { BarreAffichage, FournisseurOrigines } from "../clair/Affichage";
import { EnTetePage } from "../EnTete";
import { Requete, useRequete } from "../Etats";
import styles from "../espace.module.css";
import { construireTableau } from "../liege/donnees";
import { Liege } from "../liege/Liege";

async function charger() {
  const session = sessionCourante();
  const [t, f, r] = await Promise.all([
    trouvailles(session),
    // Sans confirmation, pas de fiche : les trouvailles sont épinglées quand même.
    fiche(session).catch((e: unknown) => {
      if (e instanceof ErreurApi && e.code === "AUCUNE_CONFIRMATION") return null;
      throw e;
    }),
    risque(session),
  ]);
  return construireTableau({ trouvailles: t, fiche: f, risque: r });
}

export function TableauExposition() {
  const requete = useRequete(charger, (t) => t.dossiers.length === 0);
  return (
    <div className={styles.page}>
      <EnTetePage titre="Tableau d'exposition" sousTitre="Toutes vos trouvailles, épinglées et reliées" aide={{
        titre: "Comment utiliser le tableau ?",
        fermee: true,
        etapes: [
          <>Chaque <b>dossier</b> regroupe une famille de trouvailles ; chaque <b>fiche</b> est une information trouvée, affichée pour vous seul.</>,
          <><b>Cliquez</b> sur une fiche (ou Tab puis Entrée) pour le détail et « Ce que vous pouvez faire ». <b>Glissez</b> pour déplacer, molette ou +/− pour zoomer.</>,
          <><b>Relier des cartes</b> tire un fil entre deux fiches ; double-clic sur le liège (ou « Ajouter un post-it ») pour une note. Rien n'est enregistré.</>,
          <>Les <b>relations visibles</b> (personnes et comptes cités près de vous) ne sont que comptées : personne n'est nommé.</>,
        ],
      }} />
      <Requete requete={requete} vide={{
        titre: "Le tableau est vide",
        texte: "Aucune trouvaille confirmée ou à vérifier : il n'y a rien à épingler.",
        lien: { href: "/espace/donnees", texte: "Voir mes données" },
      }}>
        {(tableau) => (
          <FournisseurOrigines>
            <BarreAffichage />
            <Liege tableau={tableau} />
          </FournisseurOrigines>
        )}
      </Requete>
    </div>
  );
}
