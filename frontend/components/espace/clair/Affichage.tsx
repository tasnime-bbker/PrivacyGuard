"use client";

// Affichage en clair pour le propriétaire de la session. Le masquage reste obligatoire
// pour tout ce qui part vers le modèle : seul l'affichage change ici. L'interrupteur
// « Afficher masqué » vit en mémoire seulement (aucun stockage navigateur).
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { origines as chargerOrigines, sessionCourante } from "../../../src/api/analyse";
import type { IdentifiantSession, OrigineTrouvaille, Origines, TypeIdentifiant } from "../../../src/api/analyseTypes";
import { TexteMasque } from "../Jeton";
import styles from "../espace.module.css";
import { aplatir, surfacesTiers } from "./alignement";
import { decouper } from "./surlignage";

type Affichage = { masque: boolean; basculer: () => void };

const Contexte = createContext<Affichage>({ masque: false, basculer: () => undefined });

export function FournisseurAffichage({ children }: { children: ReactNode }) {
  const [masque, setMasque] = useState(false);
  const valeur = useMemo(() => ({ masque, basculer: () => setMasque((m) => !m) }), [masque]);
  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>;
}

export function useAffichage(): Affichage {
  return useContext(Contexte);
}

export function InterrupteurMasque() {
  const { masque, basculer } = useAffichage();
  return (
    <label className={styles.interrupteur}>
      <input type="checkbox" role="switch" checked={masque} aria-checked={masque} onChange={basculer} />
      Afficher masqué
    </label>
  );
}

// --- Textes d'origine, chargés une fois par page et gardés en mémoire -----------------
type EtatOrigines = { etat: "chargement" | "ok" | "indisponible"; origines: Origines | null };

const ContexteOrigines = createContext<EtatOrigines>({ etat: "indisponible", origines: null });

export function FournisseurOrigines({ children }: { children: ReactNode }) {
  const [valeur, setValeur] = useState<EtatOrigines>({ etat: "chargement", origines: null });
  useEffect(() => {
    let actif = true;
    Promise.resolve()
      .then(() => chargerOrigines(sessionCourante()))
      .then((o) => { if (actif) setValeur(o ? { etat: "ok", origines: o } : { etat: "indisponible", origines: null }); })
      .catch(() => { if (actif) setValeur({ etat: "indisponible", origines: null }); });
    return () => { actif = false; };
  }, []);
  return <ContexteOrigines.Provider value={valeur}>{children}</ContexteOrigines.Provider>;
}

export function useOrigines(): EtatOrigines {
  return useContext(ContexteOrigines);
}

/** L'interrupteur quand le texte d'origine est là ; sinon, dit pourquoi les jetons restent. */
export function BarreAffichage() {
  const { etat } = useOrigines();
  if (etat === "chargement") return null;
  if (etat === "indisponible") {
    return (
      <p className={styles.note} role="note">
        Texte d'origine indisponible pour le moment : les extraits sont affichés masqués.
      </p>
    );
  }
  return <p className={styles.ligneBoutons}><InterrupteurMasque /></p>;
}

const TITRES: Record<TypeIdentifiant, string> = {
  name: "Votre nom", email: "Votre e-mail", phone: "Votre téléphone", handle: "Votre pseudo",
  city: "Votre ville", employer: "Votre employeur", school: "Votre établissement",
};
const LONGUEUR_MAX = 500;

/** Texte d'origine, identifiants de l'utilisateur surlignés ; l'extrait masqué à défaut. */
export function TexteClair({ extrait, origine, identifiants, longueur = LONGUEUR_MAX }: {
  extrait: string; origine?: OrigineTrouvaille; identifiants: IdentifiantSession[]; longueur?: number;
}) {
  const { masque } = useAffichage();
  if (masque || !origine) return <TexteMasque texte={extrait} />;
  const plat = aplatir(origine.texte);
  const texte = plat.length > longueur ? `${plat.slice(0, longueur).trimEnd()}…` : plat;
  const tiers = surfacesTiers(extrait, origine.texte) ?? [];
  return (
    <span className={styles.texteClair}>
      {decouper(texte, identifiants, tiers).map((m, i) => {
        if (m.marque === "moi") {
          return <mark key={i} className={styles.marqueMoi} data-marque="moi" title={m.type ? TITRES[m.type] : undefined}>{m.texte}</mark>;
        }
        if (m.marque === "tiers") {
          return <span key={i} className={styles.marqueTiers} data-marque="tiers" title="Autre personne">{m.texte}</span>;
        }
        return <span key={i}>{m.texte}</span>;
      })}
    </span>
  );
}

/** Texte d'une trouvaille d'après les origines de la page (`FournisseurOrigines`). */
export function TexteTrouvaille({ id, extrait, longueur }: { id: string; extrait: string; longueur?: number }) {
  const { origines } = useOrigines();
  return <TexteClair extrait={extrait} origine={origines?.origines[id]} identifiants={origines?.identifiants ?? []}
    longueur={longueur} />;
}
