"use client";

// Tableau d'exposition « en liège » : dossiers épinglés autour de vous, reliés par des fils.
// Souris : glisser le liège pour se déplacer, molette pour zoomer, glisser une fiche pour la
// déplacer, double-clic sur le liège pour un post-it. Clavier : Tab de fiche en fiche (le
// tableau se recentre), Entrée pour le détail, flèches et +/− sur le liège, Échap pour fermer.
// Fils et post-its restent sur la page : rien n'est enregistré.
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { TexteTrouvaille } from "../clair/Affichage";
import { libelle } from "../libelles";
import { COULEUR_RELATIONS, type CarteTableau, type Tableau } from "./donnees";
import css from "./liege.module.css";
import { machine, manuscrite } from "./polices";
import { Tiroir, type Ouverture } from "./Tiroir";

type Point = { x: number; y: number };
type Vue = { x: number; y: number; k: number };
type PostIt = { id: number; x: number; y: number; texte: string };

const FILTRES: { texte: string; garde: ((c: CarteTableau) => boolean) | null }[] = [
  { texte: "tout", garde: null },
  { texte: "critique et élevée", garde: (c) => c.gravite === "critical" || c.gravite === "high" },
  { texte: "confirmées", garde: (c) => c.detail.type === "trouvaille" && c.detail.trouvaille.statut === "confirmed" },
  { texte: "à vérifier", garde: (c) => c.aVerifier },
];

const ECART_X = 150;
const ECART_Y = 170;
const MARGE = 80;
const PAS = 60;
const inclinaison = (i: number) => (((i * 37) % 9) - 4) * 0.45;
const borneZoom = (k: number) => Math.min(2.5, Math.max(0.08, k));

/** Générateur pseudo-aléatoire à graine fixe (« Mélanger » donne toujours le même tirage). */
function aleatoire(graine: number) {
  let s = graine;
  return () => ((s = (s * 16807) % 2147483647) / 2147483647) - 0.5;
}

function fil(a: Point, b: Point, epaisseur: number, couleur: string, creux: number, attrs: Record<string, string> = {}) {
  const d = `M${a.x} ${a.y}Q${(a.x + b.x) / 2} ${(a.y + b.y) / 2 + creux} ${b.x} ${b.y}`;
  return { d, epaisseur, couleur, attrs };
}

export function Liege({ tableau }: { tableau: Tableau }) {
  const idAide = useId();
  const vueRef = useRef<HTMLElement>(null);
  const elements = useRef(new Map<string, HTMLElement>());
  const ouvreur = useRef<HTMLElement | null>(null);
  const ignorerClic = useRef(false);
  const tablRelations = tableau.relations.length > 0;

  const cles = useMemo(() => [
    ...tableau.dossiers.map((d) => d.cle), ...(tablRelations ? ["relations"] : []),
  ], [tableau, tablRelations]);
  const cartes = useMemo(() => new Map(tableau.dossiers.flatMap((d) => d.cartes.map((c) => [c.id, { carte: c, dossier: d }]))),
    [tableau]);

  const [vue, setVue] = useState<Vue>({ x: 0, y: 0, k: 1 });
  const [places, setPlaces] = useState<Record<string, Point>>({});
  const [taille, setTaille] = useState({ l: 1600, h: 1200 });
  const [decalages, setDecalages] = useState<Record<string, Point>>({});
  const [angles, setAngles] = useState<Record<string, number>>({});
  const [ouverture, setOuverture] = useState<Ouverture | null>(null);
  const [recherche, setRecherche] = useState("");
  const [filtre, setFiltre] = useState(0);
  const [modeFil, setModeFil] = useState(false);
  const [enAttente, setEnAttente] = useState<string | null>(null);
  const [fils, setFils] = useState<[string, string][]>([]);
  const [postIts, setPostIts] = useState<PostIt[]>([]);
  const [annonce, setAnnonce] = useState("");
  const [chemins, setChemins] = useState<ReturnType<typeof fil>[]>([]);
  const prochainPostIt = useRef(1);
  // Les tailles changent quand les polices arrivent : la disposition est alors refaite.
  const [policesPretes, setPolicesPretes] = useState(0);
  useEffect(() => {
    let actif = true;
    document.fonts?.ready.then(() => { if (actif) setPolicesPretes((n) => n + 1); });
    return () => { actif = false; };
  }, []);

  const enregistrer = (id: string) => (el: HTMLElement | null) => {
    if (el) elements.current.set(id, el);
    else elements.current.delete(id);
  };

  // --- Cadrage --------------------------------------------------------------------------
  const cadrer = useCallback((l: number, t: number, w: number, h: number, marge: number, kMax: number) => {
    const v = vueRef.current;
    if (!v || !v.clientWidth || !v.clientHeight || !w || !h) return;
    const k = borneZoom(Math.min((v.clientWidth * marge) / w, (v.clientHeight * marge) / h, kMax));
    setVue({ k, x: v.clientWidth / 2 - (l + w / 2) * k, y: v.clientHeight / 2 - (t + h / 2) * k });
  }, []);

  const toutVoir = useCallback(() => cadrer(0, 0, taille.l, taille.h, 0.96, 1), [cadrer, taille]);

  const allerA = useCallback((cle: string) => {
    const el = elements.current.get(cle);
    const p = places[cle];
    if (el && p) cadrer(p.x, p.y, el.offsetWidth, el.offsetHeight, 0.9, 1.1);
  }, [cadrer, places]);

  const zoomer = useCallback((facteur: number, cx?: number, cy?: number) => {
    setVue((v) => {
      const k = borneZoom(v.k * facteur);
      const f = k / v.k;
      const x0 = cx ?? (vueRef.current?.clientWidth ?? 0) / 2;
      const y0 = cy ?? (vueRef.current?.clientHeight ?? 0) / 2;
      return { k, x: x0 - (x0 - v.x) * f, y: y0 - (y0 - v.y) * f };
    });
  }, []);

  // --- Disposition des dossiers (rangées centrées, vous au milieu) ----------------------
  useLayoutEffect(() => {
    const principaux = tableau.dossiers.map((d) => d.cle);
    const moitie = Math.ceil(principaux.length / 2);
    const bas = principaux.slice(moitie);
    bas.splice(Math.floor(bas.length / 2), 0, "vous");
    const rangees = [principaux.slice(0, moitie), bas, ...(tablRelations ? [["relations"]] : [])].filter((r) => r.length);
    const mesure = (cle: string) => {
      const el = elements.current.get(cle);
      return { l: el?.offsetWidth ?? 0, h: el?.offsetHeight ?? 0 };
    };
    let y = MARGE;
    let largeur = 0;
    const infos = rangees.map((rangee) => {
      const tailles = rangee.map(mesure);
      const l = tailles.reduce((s, t) => s + t.l, 0) + ECART_X * (rangee.length - 1);
      const h = Math.max(...tailles.map((t) => t.h));
      const info = { rangee, tailles, l, h, y };
      y += h + ECART_Y;
      largeur = Math.max(largeur, l);
      return info;
    });
    const nouvelles: Record<string, Point> = {};
    for (const info of infos) {
      let x = MARGE + (largeur - info.l) / 2;
      info.rangee.forEach((cle, i) => {
        nouvelles[cle] = { x, y: info.y + (info.h - info.tailles[i].h) / 2 };
        x += info.tailles[i].l + ECART_X;
      });
    }
    setPlaces(nouvelles);
    setTaille({ l: Math.max(largeur + MARGE * 2, 800), h: Math.max(y - ECART_Y + MARGE, 600) });
  }, [tableau, tablRelations, policesPretes]);

  const premierCadrage = useRef(false);
  useEffect(() => {
    if (premierCadrage.current || Object.keys(places).length === 0) return;
    premierCadrage.current = true;
    toutVoir();
  }, [places, toutVoir]);

  // --- Fils rouges (vous → dossiers → fiches) et fils bleus (les vôtres) ----------------
  useLayoutEffect(() => {
    const pointDe = (id: string, cle: string): Point | null => {
      const el = elements.current.get(id);
      const p = places[cle];
      if (!el || !p) return null;
      const dec = decalages[id] ?? { x: 0, y: 0 };
      return { x: p.x + el.offsetLeft + el.offsetWidth / 2 + dec.x, y: p.y + el.offsetTop + 2 + dec.y };
    };
    const vous = places.vous && elements.current.get("vous")
      ? { x: places.vous.x + (elements.current.get("vous")?.offsetWidth ?? 0) / 2, y: places.vous.y + 6 }
      : null;
    const liste: ReturnType<typeof fil>[] = [];
    for (const cle of cles) {
      const titre = elements.current.get(`titre-${cle}`);
      const p = places[cle];
      if (!titre || !p) continue;
      const tete = { x: p.x + titre.offsetLeft + 18, y: p.y + titre.offsetTop + titre.offsetHeight / 2 };
      if (vous) liste.push(fil(vous, tete, 3, "#b3261e", Math.min(130, Math.hypot(tete.x - vous.x, tete.y - vous.y) * 0.14)));
      const enfants = cle === "relations"
        ? ["feuille-relations"]
        : (tableau.dossiers.find((d) => d.cle === cle)?.cartes ?? []).map((c) => c.id);
      for (const id of enfants) {
        const q = pointDe(id, cle);
        if (q) liste.push(fil(tete, q, 1.5, "#b3261ecc", 12));
      }
    }
    for (const [a, b] of fils) {
      const pa = pointDe(a, cartes.get(a)?.dossier.cle ?? "");
      const pb = pointDe(b, cartes.get(b)?.dossier.cle ?? "");
      const p = pa ?? { x: 0, y: 0 };
      const q = pb ?? { x: 0, y: 0 };
      liste.push(fil(p, q, 3.5, "#1f4e79", Math.min(90, Math.hypot(p.x - q.x, p.y - q.y) * 0.12), { "data-fil": `${a}|${b}` }));
    }
    setChemins(liste);
  }, [places, decalages, fils, cles, tableau, cartes]);

  // --- Recherche et filtre ----------------------------------------------------------------
  const motif = recherche.trim().toLowerCase();
  const trouvees = useMemo(() => (motif
    ? tableau.dossiers.flatMap((d) => d.cartes).filter((c) => c.recherche.includes(motif))
    : []), [motif, tableau]);
  const garde = FILTRES[filtre].garde;

  function chercher(aller: boolean) {
    const premiere = trouvees[0];
    if (aller && premiere) allerA(cartes.get(premiere.id)?.dossier.cle ?? "");
  }

  // --- Ouverture, fils, post-its ----------------------------------------------------------
  const fermer = useCallback(() => {
    setOuverture(null);
    ouvreur.current?.focus();
  }, []);

  function ouvrir(id: string, depuis?: HTMLElement | null) {
    const trouve = cartes.get(id);
    if (!trouve) return;
    if (depuis !== undefined) ouvreur.current = depuis ?? null;
    setOuverture({ type: "carte", ...trouve });
  }

  function choisir(id: string, bouton: HTMLElement) {
    if (ignorerClic.current) { ignorerClic.current = false; return; }
    if (!modeFil) {
      ouvrir(id, bouton);
      return;
    }
    if (enAttente === null) {
      setEnAttente(id);
      setAnnonce("Choisissez une deuxième fiche à relier.");
    } else if (enAttente === id) {
      setEnAttente(null);
      setAnnonce("Sélection annulée.");
    } else {
      const existe = fils.some(([a, b]) => (a === enAttente && b === id) || (a === id && b === enAttente));
      setFils((l) => (existe
        ? l.filter(([a, b]) => !((a === enAttente && b === id) || (a === id && b === enAttente)))
        : [...l, [enAttente, id]]));
      setAnnonce(existe ? "Fil retiré." : "Fil tiré entre les deux fiches.");
      setEnAttente(null);
    }
  }

  function ajouterPostIt(x?: number, y?: number) {
    const v = vueRef.current;
    const id = prochainPostIt.current++;
    const px = x ?? ((v?.clientWidth ?? 0) / 2 - vue.x) / vue.k - 100;
    const py = y ?? ((v?.clientHeight ?? 0) / 2 - vue.y) / vue.k - 40;
    setPostIts((l) => [...l, { id, x: px, y: py, texte: "" }]);
  }

  function melanger() {
    const r = aleatoire(7);
    const dec: Record<string, Point> = {};
    const ang: Record<string, number> = {};
    for (const d of tableau.dossiers) {
      for (const c of d.cartes) {
        dec[c.id] = { x: r() * 60, y: r() * 70 };
        ang[c.id] = r() * 10;
      }
    }
    setDecalages(dec);
    setAngles(ang);
  }

  useEffect(() => {
    const touche = (e: KeyboardEvent) => { if (e.key === "Escape" && ouverture) fermer(); };
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [ouverture, fermer]);

  // --- Souris : déplacer le liège, glisser une fiche, molette -----------------------------
  useEffect(() => {
    const v = vueRef.current;
    if (!v) return;
    const molette = (e: WheelEvent) => {
      e.preventDefault();
      const r = v.getBoundingClientRect();
      zoomer(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX - r.left, e.clientY - r.top);
    };
    v.addEventListener("wheel", molette, { passive: false });
    return () => v.removeEventListener("wheel", molette);
  }, [zoomer]);

  function appuyer(e: React.PointerEvent) {
    if (e.button !== 0) return;
    const cible = e.target as HTMLElement;
    if (cible.closest("textarea, a, input")) return;
    const article = cible.closest<HTMLElement>("[data-carte]");
    const postit = cible.closest<HTMLElement>("[data-postit]");
    let derniere = { x: e.clientX, y: e.clientY };
    let parcouru = 0;
    const bouger = (m: PointerEvent) => {
      const dx = m.clientX - derniere.x;
      const dy = m.clientY - derniere.y;
      derniere = { x: m.clientX, y: m.clientY };
      parcouru += Math.abs(dx) + Math.abs(dy);
      if (article) {
        const id = article.dataset.carte as string;
        setDecalages((d) => ({ ...d, [id]: { x: (d[id]?.x ?? 0) + dx / vue.k, y: (d[id]?.y ?? 0) + dy / vue.k } }));
      } else if (postit) {
        const id = Number(postit.dataset.postit);
        setPostIts((l) => l.map((p) => (p.id === id ? { ...p, x: p.x + dx / vue.k, y: p.y + dy / vue.k } : p)));
      } else {
        setVue((w) => ({ ...w, x: w.x + dx, y: w.y + dy }));
      }
    };
    const lacher = () => {
      if (article && parcouru >= 5) ignorerClic.current = true;
      window.removeEventListener("pointermove", bouger);
      window.removeEventListener("pointerup", lacher);
    };
    window.addEventListener("pointermove", bouger);
    window.addEventListener("pointerup", lacher);
  }

  function doubleClic(e: React.MouseEvent) {
    if ((e.target as HTMLElement).closest("[data-carte], [data-postit], [data-polaroid], h3, [data-feuille]")) return;
    const r = vueRef.current?.getBoundingClientRect();
    ajouterPostIt((e.clientX - (r?.left ?? 0) - vue.x) / vue.k - 100, (e.clientY - (r?.top ?? 0) - vue.y) / vue.k - 20);
  }

  function clavier(e: React.KeyboardEvent) {
    if (e.target !== e.currentTarget) return;
    const pas: Record<string, [number, number]> = { ArrowLeft: [PAS, 0], ArrowRight: [-PAS, 0], ArrowUp: [0, PAS], ArrowDown: [0, -PAS] };
    if (pas[e.key]) {
      e.preventDefault();
      const [dx, dy] = pas[e.key];
      setVue((v) => ({ ...v, x: v.x + dx, y: v.y + dy }));
    } else if (e.key === "+" || e.key === "=") zoomer(1.25);
    else if (e.key === "-") zoomer(1 / 1.25);
    else if (e.key === "0") toutVoir();
  }

  /** Une fiche qui reçoit le focus au clavier est ramenée à l'écran. */
  function rendreVisible(id: string, cle: string) {
    const v = vueRef.current;
    const el = elements.current.get(id);
    const p = places[cle];
    if (!v || !el || !p || !v.clientWidth) return;
    const cx = (p.x + el.offsetLeft + el.offsetWidth / 2) * vue.k + vue.x;
    const cy = (p.y + el.offsetTop + el.offsetHeight / 2) * vue.k + vue.y;
    if (cx < 40 || cy < 40 || cx > v.clientWidth - 40 || cy > v.clientHeight - 40) {
      setVue((w) => ({ ...w, x: w.x + v.clientWidth / 2 - cx, y: w.y + v.clientHeight / 2 - cy }));
    }
  }

  const nbFiches = (n: number) => `${n} fiche${n > 1 ? "s" : ""}`;
  const style = (s: Record<string, string | number>) => s as CSSProperties;

  return (
    <div data-liege className={`${css.racine} ${manuscrite.variable} ${machine.variable}`}>
      <div className={css.barre}>
        <input type="search" className={css.recherche} aria-label="Rechercher dans le tableau"
          placeholder="Chercher un mot ou un site" value={recherche}
          onChange={(e) => setRecherche(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") chercher(true); }} />
        <span className={css.compte} role="status">{motif ? `${trouvees.length} trouvé(s)` : ""}</span>
        <button type="button" onClick={(e) => { ouvreur.current = e.currentTarget; setOuverture({ type: "ensemble" }); }}>
          Vue d'ensemble
        </button>
        <button type="button" onClick={toutVoir}>Tout le tableau</button>
        <button type="button" onClick={melanger}>Mélanger</button>
        <button type="button" aria-pressed={modeFil} onClick={() => { setModeFil((m) => !m); setEnAttente(null); }}>
          Relier des cartes
        </button>
        <button type="button" onClick={() => { setFils([]); setAnnonce("Fils effacés."); }}>Effacer mes fils</button>
        <button type="button" onClick={() => setFiltre((f) => (f + 1) % FILTRES.length)}>{`Afficher : ${FILTRES[filtre].texte}`}</button>
        <button type="button" onClick={() => ajouterPostIt()}>Ajouter un post-it</button>
        <button type="button" aria-label="Zoomer" onClick={() => zoomer(1.4)}>+</button>
        <button type="button" aria-label="Dézoomer" onClick={() => zoomer(1 / 1.4)}>−</button>
        <nav className={css.dossiersNav} aria-label="Dossiers du tableau">
          <button type="button" style={style({ "--c": "#f3ead2" })} onClick={() => allerA("vous")}>Vous</button>
          {tableau.dossiers.map((d) => (
            <button key={d.cle} type="button" style={style({ "--c": d.couleur })} onClick={() => allerA(d.cle)}>{d.titre}</button>
          ))}
          {tablRelations && (
            <button type="button" style={style({ "--c": COULEUR_RELATIONS })} onClick={() => allerA("relations")}>Relations visibles</button>
          )}
        </nav>
      </div>
      <p className={css.masque} aria-live="polite">{annonce}</p>

      <section ref={vueRef} className={css.vue} aria-label="Tableau en liège" aria-describedby={idAide} tabIndex={0}
        data-mode-fil={modeFil || undefined} onPointerDown={appuyer} onDoubleClick={doubleClic} onKeyDown={clavier}>
        <div data-plateau className={css.plateau}
          style={{ width: taille.l, height: taille.h, transform: `translate(${vue.x}px, ${vue.y}px) scale(${vue.k})` }}>
          <svg className={css.fils} width={taille.l} height={taille.h} aria-hidden="true" focusable="false">
            {chemins.map((c, i) => (
              <g key={i}>
                <path d={c.d} stroke="rgba(0,0,0,.3)" strokeWidth={c.epaisseur + 2} transform="translate(2 4)" fill="none" />
                <path d={c.d} stroke={c.couleur} strokeWidth={c.epaisseur} fill="none" strokeLinecap="round" {...c.attrs} />
              </g>
            ))}
          </svg>

          <div ref={enregistrer("vous")} data-polaroid className={css.vous} style={places.vous ? { left: places.vous.x, top: places.vous.y } : undefined}>
            <div className={css.polaroid}>
              <i className={css.punaise} aria-hidden="true" />
              <svg viewBox="0 0 100 100" aria-hidden="true" focusable="false">
                <circle cx="50" cy="38" r="17" fill="#6c665b" />
                <path d="M14 100c2-26 18-36 36-36s34 10 36 36z" fill="#6c665b" />
              </svg>
              <b>VOUS</b>
              <small>vue masquée</small>
              <span className={css.cachet}>
                {tableau.score ? `${tableau.score.score} · ${libelle("niveau", tableau.score.niveau).toLowerCase()}` : "exposé"}
              </span>
            </div>
            <p className={css.memo}>
              Tout ce que l'analyse a trouvé, épinglé. Chaque dossier est une famille : cliquez une fiche pour le détail,
              glissez-la pour la déplacer, double-cliquez sur le liège pour un post-it. Rien de ce que vous ajoutez n'est enregistré.
            </p>
          </div>

          {tableau.dossiers.map((d) => {
            const colonnes = d.cartes.length > 9 ? 3 : d.cartes.length > 3 ? 2 : 1;
            return (
              <section key={d.cle} ref={enregistrer(d.cle)} className={css.dossier} aria-labelledby={`${idAide}-${d.cle}`}
                style={style({ "--c": d.couleur, ...(places[d.cle] ? { left: places[d.cle].x, top: places[d.cle].y } : {}) })}>
                <h3 id={`${idAide}-${d.cle}`} ref={enregistrer(`titre-${d.cle}`)} className={css.onglet}>
                  <i className={css.punaise} aria-hidden="true" />{d.titre}
                  <small>{` · ${nbFiches(d.cartes.length)}`}</small>
                </h3>
                <div className={css.grille} style={style({ "--cols": colonnes })}>
                  {d.cartes.map((c, i) => {
                    const dec = decalages[c.id];
                    const etatRecherche = motif ? (c.recherche.includes(motif) ? "trouve" : "estompe") : undefined;
                    const estompe = garde !== null && !garde(c);
                    return (
                      <article key={c.id} ref={enregistrer(c.id)} data-carte={c.id} className={css.fiche}
                        data-recherche={etatRecherche} data-estompe={estompe || undefined}
                        data-attente={enAttente === c.id || undefined}
                        data-ouverte={ouverture?.type === "carte" && ouverture.carte.id === c.id || undefined}
                        style={style({ "--t": `${angles[c.id] ?? inclinaison(i + d.cle.length)}deg`,
                          translate: dec ? `${dec.x}px ${dec.y}px` : undefined } as Record<string, string>)}>
                        <i className={css.punaise} aria-hidden="true" />
                        <h4>
                          <button type="button" className={css.ouvrir} onClick={(e) => choisir(c.id, e.currentTarget)}
                            onFocus={() => rendreVisible(c.id, d.cle)}>{c.titre}</button>
                        </h4>
                        <p>{c.detail.type === "trouvaille"
                          ? <TexteTrouvaille id={c.detail.trouvaille.id} extrait={c.detail.trouvaille.extrait} longueur={110} />
                          : c.resume}</p>
                        <span className={css.plus}>{c.aVerifier ? "À vérifier · détail" : "Cliquer pour le détail"}</span>
                        {c.tampon && <span className={css.tampon} data-style={c.tampon.style}>{c.tampon.texte}</span>}
                      </article>
                    );
                  })}
                </div>
              </section>
            );
          })}

          {tablRelations && (
            <section ref={enregistrer("relations")} className={css.dossier} aria-labelledby={`${idAide}-relations`}
              style={style({ "--c": COULEUR_RELATIONS, ...(places.relations ? { left: places.relations.x, top: places.relations.y } : {}) })}>
              <h3 id={`${idAide}-relations`} ref={enregistrer("titre-relations")} className={css.onglet}>
                <i className={css.punaise} aria-hidden="true" />Relations visibles<small> · des tiers, comptés seulement</small>
              </h3>
              <div ref={enregistrer("feuille-relations")} data-feuille className={css.feuille}>
                <i className={css.punaise} aria-hidden="true" />
                <h4>Personnes et comptes cités près de vous</h4>
                <p>Ils ne sont jamais nommés ici : seul leur nombre apparaît.</p>
                <ul className={css.etiquettes}>
                  {tableau.relations.map((r, i) => (
                    <li key={r.libelle} style={style({ "--t": `${inclinaison(i)}deg` })}>
                      {r.libelle}
                      <small>{`${r.mentions} mention${r.mentions > 1 ? "s" : ""} · ${r.trouvailles} trouvaille${r.trouvailles > 1 ? "s" : ""}`}</small>
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          )}

          {postIts.map((p) => (
            <div key={p.id} data-postit={p.id} className={css.postit} style={{ left: p.x, top: p.y }}>
              <button type="button" className={css.agrafe} aria-label={`Arracher le post-it ${p.id}`}
                onClick={() => setPostIts((l) => l.filter((x) => x.id !== p.id))}>glisser ici · × arracher</button>
              <textarea aria-label={`Post-it ${p.id}`} autoFocus value={p.texte} placeholder="Écrire une note…"
                onChange={(e) => setPostIts((l) => l.map((x) => (x.id === p.id ? { ...x, texte: e.target.value } : x)))} />
            </div>
          ))}
        </div>
      </section>

      <p id={idAide} className={css.masque}>
        Flèches : déplacer le tableau. Plus et moins : zoomer. Zéro : tout le tableau. Tab : passer d'une fiche à l'autre,
        Entrée : ouvrir le détail, Échap : le fermer.
      </p>
      <div className={css.legende}>
        <span><i data-style="high" />critique ou élevée</span>
        <span><i data-style="medium" />moyenne</span>
        <span><i data-style="low" />faible</span>
        <span><i data-style="info" />certitude de la fiche</span>
      </div>

      {ouverture && (
        <Tiroir ouverture={ouverture} tableau={tableau} onFermer={fermer}
          onOuvrir={(id) => ouvrir(id)} onAller={(cle) => { setOuverture(null); allerA(cle); }} />
      )}
    </div>
  );
}
