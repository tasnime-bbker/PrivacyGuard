"use client";

import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";
import { TexteTrouvaille } from "../clair/Affichage";
import { date, nombre, nomSource, pourcent } from "../format";
import { libelle, libelleCategorie } from "../libelles";
import { CONSEIL_ATTRIBUT, CONSEIL_CATEGORIE, PROTECTION } from "./conseils";
import type { CarteTableau, Dossier, Tableau } from "./donnees";
import css from "./liege.module.css";

export type Ouverture =
  | { type: "carte"; carte: CarteTableau; dossier: Dossier }
  | { type: "ensemble" };

/** Tiroir de détail, à droite du tableau. Le focus va sur « Fermer » à l'ouverture. */
export function Tiroir({ ouverture, tableau, onFermer, onOuvrir, onAller }: {
  ouverture: Ouverture;
  tableau: Tableau;
  onFermer: () => void;
  onOuvrir: (id: string) => void;
  onAller: (cle: string) => void;
}) {
  const fermer = useRef<HTMLButtonElement>(null);
  const cle = ouverture.type === "carte" ? ouverture.carte.id : "ensemble";
  useEffect(() => { fermer.current?.focus(); }, [cle]);

  const titre = ouverture.type === "carte" ? ouverture.carte.titre : "Vue d'ensemble";
  const couleur = ouverture.type === "carte" ? ouverture.dossier.couleur : "#f3ead2";
  return (
    <aside className={css.tiroir} aria-label={`Détail : ${titre}`} style={{ "--c": couleur } as React.CSSProperties}>
      <header>
        <button ref={fermer} type="button" className={css.fermer} aria-label="Fermer le détail" onClick={onFermer}>×</button>
        <small>{ouverture.type === "carte" ? ouverture.dossier.titre : "Tout le tableau"}</small>
        <h2>{titre}</h2>
        {ouverture.type === "carte" && ouverture.carte.tampon && (
          <span className={css.tampon} data-style={ouverture.carte.tampon.style}>{ouverture.carte.tampon.texte}</span>
        )}
      </header>
      <div className={css.tiroirCorps}>
        {ouverture.type === "ensemble"
          ? <Ensemble tableau={tableau} onAller={onAller} />
          : <DetailCarte carte={ouverture.carte} dossier={ouverture.dossier} tableau={tableau} onOuvrir={onOuvrir} />}
      </div>
    </aside>
  );
}

function Lignes({ lignes }: { lignes: [string, ReactNode][] }) {
  return <dl>{lignes.map(([k, v]) => <div key={k} className={css.ligne}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}

function Conseil({ children }: { children: ReactNode }) {
  return <div className={css.conseil}><b>Ce que vous pouvez faire</b>{children}</div>;
}

function DetailCarte({ carte, dossier, tableau, onOuvrir }: {
  carte: CarteTableau; dossier: Dossier; tableau: Tableau; onOuvrir: (id: string) => void;
}) {
  const d = carte.detail;
  const voisines = dossier.cartes.filter((c) => c.id !== carte.id);
  const toutes = new Map(tableau.dossiers.flatMap((x) => x.cartes).map((c) => [c.id, c]));
  let corps: ReactNode;
  switch (d.type) {
    case "trouvaille": {
      const t = d.trouvaille;
      corps = (
        <>
          <p className={css.chapeau}><TexteTrouvaille id={t.id} extrait={t.extrait} /></p>
          <Lignes lignes={[
            ["Catégorie", libelleCategorie(t)],
            ["Trouvé par", nomSource(t)],
            ["Source", libelle("mode", t.mode)],
            ["Probabilité que ce soit vous", `${pourcent(t.probabilite)} %`],
            ["Statut", libelle("statutTrouvaille", t.statut)],
            ["Observée le", date(t.observeeLe)],
            ...(t.publieeLe ? [["Publiée le", date(t.publieeLe)] as [string, ReactNode]] : []),
            ["Poids dans le score", d.points > 0 ? `${nombre(d.points)} points` : "ne compte pas dans le score"],
          ]} />
          {carte.aVerifier && (
            <p><Link href="/espace/donnees">Confirmer sur « Mes données exposées »</Link></p>
          )}
          <Conseil>
            {d.actions.length > 0 ? (
              <>
                <ul>
                  {d.actions.map((a) => (
                    <li key={a.rang}>
                      {`${libelle("action", a.code)} — effort ${libelle("effort", a.effort).toLowerCase()}, −${nombre(a.gain)} pts`}
                    </li>
                  ))}
                </ul>
                <Link href="/espace/actions">Ouvrir le plan d'action</Link>
              </>
            ) : <p>{CONSEIL_CATEGORIE[t.categorie]}</p>}
          </Conseil>
        </>
      );
      break;
    }
    case "attribut":
      corps = (
        <>
          <Lignes lignes={[
            ["Trouvé sur", d.sources.join(", ") || "non précisé"],
            ["Moyen", d.attribut.modes.map((m) => libelle("mode", m)).join(", ") || "non précisé"],
            ["Observé le", date(d.attribut.observeLe)],
            ["Certitude", `${pourcent(d.attribut.confiance)} %`],
          ]} />
          <Conseil><p>{CONSEIL_ATTRIBUT}</p></Conseil>
        </>
      );
      break;
    case "scenario":
      corps = (
        <>
          <p className={css.chapeau}>{d.scenario.explication}</p>
          <Lignes lignes={[["Informations utilisées", d.scenario.types.map((t) => libelle("attribut", t)).join(", ")]]} />
          <Conseil><p>{PROTECTION[d.scenario.code]}</p></Conseil>
        </>
      );
      break;
    case "source":
      corps = (
        <>
          <Lignes lignes={[
            ["Trouvailles", String(d.trouvailles.length)],
            ["Moyen", d.modes.map((m) => libelle("mode", m)).join(", ")],
          ]} />
          <div className={css.renvois}>
            <b>Trouvailles de ce site</b>
            {d.trouvailles.map((id) => toutes.get(id)).filter((c): c is CarteTableau => c !== undefined).map((c) => (
              <button key={c.id} type="button" onClick={() => onOuvrir(c.id)}>{`${c.titre} — ${c.tampon?.texte ?? ""}`}</button>
            ))}
          </div>
        </>
      );
      break;
  }
  return (
    <>
      {corps}
      {voisines.length > 0 && (
        <div className={css.renvois}>
          <b>{`Aussi dans « ${dossier.titre} »`}</b>
          {voisines.map((c) => <button key={c.id} type="button" onClick={() => onOuvrir(c.id)}>{c.titre}</button>)}
        </div>
      )}
    </>
  );
}

function Ensemble({ tableau, onAller }: { tableau: Tableau; onAller: (cle: string) => void }) {
  const cartes = tableau.dossiers.flatMap((d) => d.cartes);
  const trouvailles = cartes.filter((c) => c.detail.type === "trouvaille");
  const parGravite = (["critical", "high", "medium", "low"] as const)
    .map((g) => [g, trouvailles.filter((c) => c.gravite === g).length] as const)
    .filter(([, n]) => n > 0);
  return (
    <>
      <Lignes lignes={[
        ["Fiches", String(cartes.length)],
        ["Trouvailles épinglées", String(trouvailles.length)],
        ["Dont à vérifier", String(trouvailles.filter((c) => c.aVerifier).length)],
        ...parGravite.map(([g, n]) => [`Gravité ${libelle("niveau", g).toLowerCase()}`, String(n)] as [string, ReactNode]),
        ["Relations visibles (mentions)", String(tableau.relations.reduce((s, r) => s + r.mentions, 0))],
        ...(tableau.score ? [["Score d'exposition", `${tableau.score.score} / 100`] as [string, ReactNode]] : []),
      ]} />
      <div className={css.renvois}>
        <b>Aller à un dossier</b>
        {tableau.dossiers.map((d) => (
          <button key={d.cle} type="button" style={{ "--c": d.couleur } as React.CSSProperties} onClick={() => onAller(d.cle)}>
            {d.titre}
          </button>
        ))}
      </div>
    </>
  );
}
