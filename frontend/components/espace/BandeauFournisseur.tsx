"use client";

import { useEffect, useState } from "react";
import { etatAnalyse, sessionCourante } from "../../src/api/analyse";
import styles from "./espace.module.css";

export const TEXTE_MODE_DEMO =
  "Mode démo : l'analyse utilise un service d'IA externe ; seules des données masquées lui sont envoyées.";

/** Bandeau discret du mode démo (ADR-0014). Le serveur ne donne qu'un booléen ;
 *  sans session ou en cas d'erreur, rien n'est affiché. */
export function BandeauFournisseur() {
  const [externe, setExterne] = useState(false);
  useEffect(() => {
    let actif = true;
    let session: string;
    try {
      session = sessionCourante();
    } catch {
      return;
    }
    etatAnalyse(session)
      .then((etat) => { if (actif) setExterne(etat.fournisseurExterne === true); })
      .catch(() => { /* bandeau facultatif : une erreur ne s'affiche pas ici */ });
    return () => { actif = false; };
  }, []);
  if (!externe) return null;
  return <p className={styles.bandeauDemo} role="note">{TEXTE_MODE_DEMO}</p>;
}
