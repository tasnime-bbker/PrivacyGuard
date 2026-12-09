"use client";

// Les 4 états d'une page de l'espace : chargement, vide, erreur (avec « Réessayer »),
// données. Une étape manquante du parcours (pas de session, analyse non lancée…)
// n'est pas une erreur : elle devient un état vide avec un lien vers l'étape à faire.
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ErreurApi } from "../../src/api/analyse";
import styles from "./espace.module.css";

type EtatRequete<D> =
  | { etat: "chargement" }
  | { etat: "vide"; donnees: D }
  | { etat: "erreur"; erreur: ErreurApi }
  | { etat: "donnees"; donnees: D };

export type Requete<D> = EtatRequete<D> & { recharger: () => void };

const ERREUR_INATTENDUE = "Une erreur inattendue est survenue. Réessayez dans un instant.";

export function enErreurApi(erreur: unknown): ErreurApi {
  return erreur instanceof ErreurApi ? erreur : new ErreurApi("INATTENDUE", ERREUR_INATTENDUE, 0);
}

/** Charge des données au montage et à chaque `recharger()` ; ignore une réponse périmée. */
export function useRequete<D>(charger: () => Promise<D>, estVide?: (donnees: D) => boolean): Requete<D> {
  const [etat, setEtat] = useState<EtatRequete<D>>({ etat: "chargement" });
  const tour = useRef(0);
  const chargerRef = useRef(charger);
  const estVideRef = useRef(estVide);
  chargerRef.current = charger;
  estVideRef.current = estVide;

  const recharger = useCallback(() => {
    const numero = ++tour.current;
    setEtat({ etat: "chargement" });
    chargerRef.current().then(
      (donnees) => {
        if (numero !== tour.current) return;
        setEtat(estVideRef.current?.(donnees) ? { etat: "vide", donnees } : { etat: "donnees", donnees });
      },
      (erreur: unknown) => {
        if (numero === tour.current) setEtat({ etat: "erreur", erreur: enErreurApi(erreur) });
      },
    );
  }, []);

  useEffect(() => {
    recharger();
    return () => { tour.current += 1; };
  }, [recharger]);

  return { ...etat, recharger };
}

export function Chargement({ texte = "Chargement…" }: { texte?: string }) {
  return <p className={styles.etat} role="status" aria-live="polite">{texte}</p>;
}

export type ContenuVide = { titre: string; texte?: string; lien?: { href: string; texte: string }; action?: ReactNode };

export function Vide({ titre, texte, lien, action }: ContenuVide) {
  return (
    <div className={styles.etat} data-etat="vide">
      <p className={styles.etatTitre}>{titre}</p>
      {texte && <p>{texte}</p>}
      {lien && <Link className={styles.bouton} data-variante="primary" href={lien.href}>{lien.texte}</Link>}
      {action}
    </div>
  );
}

export function Erreur({ message, onReessayer }: { message: string; onReessayer?: () => void }) {
  return (
    <div className={styles.etat} data-etat="erreur" role="alert">
      <p className={styles.etatTitre}>Impossible d'afficher cette page</p>
      <p>{message}</p>
      {onReessayer && <button type="button" className={styles.bouton} onClick={onReessayer}>Réessayer</button>}
    </div>
  );
}

/** Étapes du parcours qui manquent : un état vide avec le lien vers l'étape à faire. */
export const ETAPES_MANQUANTES: Record<string, ContenuVide> = {
  SESSION_ABSENTE: {
    titre: "Aucune vérification en cours",
    texte: "Lancez d'abord une vérification de votre identité et de vos comptes.",
    lien: { href: "/check", texte: "Lancer une vérification" },
  },
  COLLECTE_EN_COURS: {
    titre: "La collecte n'est pas terminée",
    texte: "Attendez la fin de la recherche, puis revenez ici.",
    lien: { href: "/results", texte: "Suivre la collecte" },
  },
  ANALYSE_NON_LANCEE: {
    titre: "Vos résultats ne sont pas encore analysés",
    texte: "Lancez l'analyse depuis la page « Mes données exposées ».",
    lien: { href: "/espace/donnees", texte: "Analyser mes résultats" },
  },
  ANALYSE_EN_COURS: {
    titre: "L'analyse de vos résultats est en cours",
    texte: "Cette page s'affichera dès qu'elle sera terminée.",
    lien: { href: "/espace/donnees", texte: "Suivre l'analyse" },
  },
  ANALYSE_ECHOUEE: {
    titre: "L'analyse de vos résultats a échoué",
    texte: "Relancez-la depuis la page « Mes données exposées ».",
    lien: { href: "/espace/donnees", texte: "Relancer l'analyse" },
  },
  AUCUNE_CONFIRMATION: {
    titre: "Aucune donnée confirmée",
    texte: "Indiquez quelles trouvailles vous concernent : la fiche se construit à partir d'elles.",
    lien: { href: "/espace/donnees", texte: "Confirmer mes données" },
  },
};

const MASQUAGE_INDISPONIBLE =
  "Le masquage des données personnelles n'est pas installé sur ce serveur : aucun texte n'est envoyé pour analyse.";

/** Une erreur d'appel : étape manquante (lien), masquage absent (explication) ou erreur (« Réessayer »). */
export function ErreurOuEtape({ erreur, onReessayer }: { erreur: ErreurApi; onReessayer?: () => void }) {
  const etape = ETAPES_MANQUANTES[erreur.code];
  if (etape) return <Vide {...etape} />;
  if (erreur.code === "MASQUAGE_INDISPONIBLE") return <Erreur message={MASQUAGE_INDISPONIBLE} />;
  return <Erreur message={erreur.message} onReessayer={onReessayer} />;
}

/** Rend l'état d'une requête ; `children` reçoit les données. */
export function Requete<D>({ requete, vide, chargement, children }: {
  requete: Requete<D>;
  vide: ContenuVide;
  chargement?: string;
  children: (donnees: D) => ReactNode;
}) {
  switch (requete.etat) {
    case "chargement":
      return <Chargement texte={chargement} />;
    case "vide":
      return <Vide {...vide} />;
    case "erreur":
      return <ErreurOuEtape erreur={requete.erreur} onReessayer={requete.recharger} />;
    case "donnees":
      return <>{children(requete.donnees)}</>;
  }
}
