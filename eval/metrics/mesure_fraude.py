#!/usr/bin/env python3
"""Mesure de l'analyse de fraude sur `fraude_v1.json` (B7, FR-D13, NFR-06).

Chaque cas passe par la VRAIE chaîne `app.fraud.analyser_message` : masquage
(sans GLiNER), safe_inspect en sous-processus, un appel au modèle par la passerelle,
barème v1. La décision binaire est celle déclarée AVANT toute mesure :
fraude si score >= 50 (`est_fraude`, ADR-0010). Classe positive : `fraude`.

Protocole (décision du 2026-12-07) :
  - `--split calibrage` : seul jeu autorisé pour régler le barème (v1 → v1.1) ;
  - `--split test`      : mesuré UNE SEULE FOIS, c'est le chiffre publié.
Le rapport refuse d'écraser un résultat existant sans `--force`.

Le rapport ne contient AUCUN texte de cas, aucune URL, aucune sortie du modèle :
identifiants de cas, comptes, taux, scores, noms de signaux, statuts, durées.

Usage (depuis la racine du dépôt, Ollama démarré) :
    python eval/metrics/mesure_fraude.py --split calibrage --limite 4 --out <préfixe d'essai>
    python eval/metrics/mesure_fraude.py --split calibrage
    python eval/metrics/mesure_fraude.py --split test

Le découpage stratifié du jeu (`decoupage_stratifie`) vit aussi ici : il a produit
le champ `split` de chaque cas, et un test le rejoue pour le vérifier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

for _flux in (sys.stdout, sys.stderr):
    if hasattr(_flux, "reconfigure"):
        _flux.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.contracts_models import FraudSignalName  # noqa: E402
from app.fraud import (  # noqa: E402
    BAREME_DEFAUT,
    BAREMES,
    CONFIG_DEFAUT,
    CONFIGS,
    BaremeFraude,
    ConfigLinguistique,
    MessageSuspect,
    analyser_message,
    est_fraude,
)
from app.fraud.bareme import niveau, score, signaux_notes  # noqa: E402
from app.fraud.linguistique import DELAI_LINGUISTIQUE_S  # noqa: E402
from app.llm_gateway import (  # noqa: E402
    MODELE_DEFAUT,
    ErreurPasserelle,
    interroger_modele_valide,
)

DATASET = ROOT / "eval" / "datasets" / "fraude_v1.json"
# Rapports antérieurs au champ `delai_modele_s` : mesurés avec l'ancien délai du moteur.
DELAI_HISTORIQUE_S = 20.0
OUT_DEFAUT = ROOT / "eval" / "reports" / "resultats_fraude_v1"
SPLITS = ("calibrage", "test")
BUDGET_MS = 30_000  # NFR-06
CIBLE_F1 = 0.90     # FR-D13


# --- Découpage stratifié -----------------------------------------------------------
def strate(cas: dict) -> tuple[str, str, str]:
    return (cas["label"], cas["lang"], cas["kind"])


def decoupage_stratifie(cas_liste: Iterable[dict], graine: int,
                        part: float = 0.25) -> dict[str, str]:
    """`id -> calibrage|test`, stratifié par (label, lang, kind).

    Quota de calibrage par strate : `part × taille`, arrondi par la méthode du plus
    grand reste pour que le total vaille exactement `round(part × N)` ; les ex æquo
    sont départagés par la graine. Dans chaque strate, les cas de calibrage sont
    tirés au hasard (graine). Déterministe : mêmes cas + même graine → même découpage.
    """
    rng = random.Random(graine)
    groupes: dict[tuple, list[str]] = defaultdict(list)
    for cas in cas_liste:
        groupes[strate(cas)].append(cas["id"])
    cles = sorted(groupes)
    ids_melanges = {}
    for cle in cles:
        ids = sorted(groupes[cle])
        rng.shuffle(ids)
        ids_melanges[cle] = ids
    total = sum(len(v) for v in groupes.values())
    quotas = {cle: math.floor(part * len(groupes[cle])) for cle in cles}
    reste = round(part * total) - sum(quotas.values())
    ordre = cles[:]
    rng.shuffle(ordre)  # départage des ex æquo
    ordre.sort(key=lambda c: -(part * len(groupes[c]) - quotas[c]))
    for cle in ordre[:max(0, reste)]:
        quotas[cle] += 1
    return {i: ("calibrage" if rang < quotas[cle] else "test")
            for cle in cles for rang, i in enumerate(ids_melanges[cle])}


# --- Outils ------------------------------------------------------------------------
def percentile(valeurs: list[float], p: float) -> float:
    """Centile au plus proche rang."""
    if not valeurs:
        return 0.0
    ordonnees = sorted(valeurs)
    return ordonnees[max(0, math.ceil(p / 100 * len(ordonnees)) - 1)]


def ratio(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _fichier(out: Path, extension: str) -> Path:
    # Pas de with_suffix : un préfixe comme « …_v1.1 » perdrait son « .1 ».
    return out.with_name(out.name + extension)


def verifier_destination(out: Path, force: bool) -> None:
    """Refuse d'écraser un rapport existant sans --force (avant tout appel)."""
    existants = [p for p in (_fichier(out, ".json"), _fichier(out, ".md")) if p.exists()]
    if existants and not force:
        raise SystemExit(f"refus : {out.name} existe déjà ({len(existants)} fichier(s)). "
                         "Choisir un autre --out, ou --force.")


def _commande(args: list[str]) -> str | None:
    try:
        sortie = subprocess.run(args, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if sortie.returncode != 0:
        return None
    return sortie.stdout.strip() or None


def commit() -> dict:
    sha = _commande(["git", "-C", str(ROOT), "rev-parse", "HEAD"])
    sale = _commande(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"])
    return {"sha": sha, "arbre_modifie": bool(sale)}


def charger(chemin: Path = DATASET) -> tuple[dict, bytes]:
    brut = chemin.read_bytes()
    return json.loads(brut), brut


# --- Mesure ------------------------------------------------------------------------
def mesurer(cas_liste: list[dict], *, analyser: Callable = analyser_message,
            options: dict | None = None, bareme: BaremeFraude = BAREME_DEFAUT) -> list[dict]:
    """Une ligne de MÉTADONNÉES par cas ; aucun texte n'en sort."""
    options = options or {}
    lignes = []
    for cas in cas_liste:
        message = MessageSuspect(cas["contenu"].encode("utf-8"), kind=cas["kind"],
                                 lang=cas["lang"])
        depart = time.perf_counter()
        verdict = analyser(message, analysis_id=cas["id"], bareme=bareme, **options)
        mur_ms = round((time.perf_counter() - depart) * 1000)
        lignes.append({
            "id": cas["id"], "label": cas["label"], "lang": cas["lang"], "kind": cas["kind"],
            "categorie": cas["categorie"], "difficulte": cas["difficulte"],
            "score": verdict.score, "niveau": verdict.level.value,
            "predit": "fraude" if est_fraude(verdict.score, bareme) else "legitime",
            "signaux": [s.name.value for s in verdict.signals],
            "linguistique": verdict.linguistic_status, "technique": verdict.technical_status,
            "duree_ms": verdict.duration_ms, "mur_ms": mur_ms,
        })
    return lignes


def rescorer(lignes_source: list[dict], bareme: BaremeFraude) -> list[dict]:
    """Rejoue le BARÈME sur les signaux déjà relevés, sans aucun appel au modèle.

    Valide car les signaux relevés ne dépendent pas du barème : seuls les points,
    le score, le niveau et la décision changent. Ne s'applique qu'à un barème qui
    note les mêmes signaux (un signal nouveau n'a pas été relevé par la source).
    """
    lignes = []
    for source in lignes_source:
        signaux = signaux_notes([FraudSignalName(s) for s in source["signaux"]], bareme)
        valeur = score(signaux)
        lignes.append({**source, "score": valeur, "niveau": niveau(valeur, bareme).value,
                       "predit": "fraude" if est_fraude(valeur, bareme) else "legitime"})
    return lignes


def rechauffer(modele: str, config: ConfigLinguistique) -> None:
    """Un appel neutre AVANT la mesure, avec la consigne et le schéma du gabarit mesuré :
    le chargement à froid du modèle ne doit pas compter dans la latence ni provoquer un
    dépassement de délai sur le premier cas."""
    prompt, _ = config.construire_prompt("Bonjour, à demain.")
    try:
        interroger_modele_valide(prompt, config.schema, systeme=config.systeme,
                                 modele=modele, delai_s=180.0, reprise=False)
    except ErreurPasserelle as exc:
        print(f"préchauffage en échec ({type(exc).__name__}), mesure poursuivie")


def matrice(lignes: list[dict]) -> dict:
    vp = sum(1 for x in lignes if x["label"] == "fraude" and x["predit"] == "fraude")
    fn = sum(1 for x in lignes if x["label"] == "fraude" and x["predit"] == "legitime")
    fp = sum(1 for x in lignes if x["label"] == "legitime" and x["predit"] == "fraude")
    vn = sum(1 for x in lignes if x["label"] == "legitime" and x["predit"] == "legitime")
    precision = ratio(vp, vp + fp)
    rappel = ratio(vp, vp + fn)
    f1 = (round(2 * precision * rappel / (precision + rappel), 4)
          if precision and rappel else 0.0 if (vp + fp) and (vp + fn) else None)
    return {"n": len(lignes), "vp": vp, "fn": fn, "fp": fp, "vn": vn,
            "precision": precision, "rappel": rappel, "f1": f1,
            "exactitude": ratio(vp + vn, len(lignes))}


def _par(lignes: list[dict], cle: str) -> dict:
    groupes: dict[str, list[dict]] = defaultdict(list)
    for x in lignes:
        groupes[x[cle]].append(x)
    return {k: matrice(v) for k, v in sorted(groupes.items())}


def agreger(lignes: list[dict]) -> dict:
    durees = [x["duree_ms"] for x in lignes]
    signaux = {label: Counter(s for x in lignes if x["label"] == label for s in x["signaux"])
               for label in ("fraude", "legitime")}
    return {
        "global": matrice(lignes),
        "par_langue": _par(lignes, "lang"),
        "par_format": _par(lignes, "kind"),
        "par_difficulte": _par(lignes, "difficulte"),
        "par_categorie": _par(lignes, "categorie"),
        "latence_ms": {
            "p50": percentile(durees, 50), "p95": percentile(durees, 95),
            "max": max(durees, default=0), "hors_budget": sum(d > BUDGET_MS for d in durees),
        },
        "statuts": {
            "linguistique": dict(Counter(x["linguistique"] for x in lignes)),
            "technique": dict(Counter(x["technique"] for x in lignes)),
        },
        "niveaux": dict(Counter(x["niveau"] for x in lignes)),
        "signaux_par_classe": {k: dict(v.most_common()) for k, v in signaux.items()},
        "faux_negatifs": sorted(x["id"] for x in lignes
                                if x["label"] == "fraude" and x["predit"] == "legitime"),
        "faux_positifs": sorted(x["id"] for x in lignes
                                if x["label"] == "legitime" and x["predit"] == "fraude"),
    }


# --- Rapport -----------------------------------------------------------------------
def _f(v: float | None) -> str:
    return "—" if v is None else f"{v:.3f}".replace(".", ",")


def _table(titre: str, groupes: dict) -> list[str]:
    lignes = [f"### {titre}", "", "| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |",
              "|---|---|---|---|---|---|---|---|---|"]
    for nom, m in groupes.items():
        lignes.append(f"| {nom} | {m['n']} | {m['vp']} | {m['fn']} | {m['fp']} | {m['vn']} | "
                      f"{_f(m['precision'])} | {_f(m['rappel'])} | {_f(m['f1'])} |")
    return lignes + [""]


def rapport_md(meta: dict, r: dict) -> str:
    g = r["global"]
    atteint = g["f1"] is not None and g["f1"] >= CIBLE_F1
    lat = r["latence_ms"]
    out = [
        f"# Analyse de fraude — fraude_v1, partie `{meta['split']}`", "",
        f"- **Date** : {meta['date']} — **commit** `{meta['commit']['sha']}`"
        + (" (arbre modifié)" if meta["commit"]["arbre_modifie"] else ""),
        f"- **Modèle** : {meta['modele']} — **gabarit** {meta.get('gabarit', 'v1')} — "
        f"**barème** {meta['bareme']} — délai du modèle "
        f"{meta.get('delai_modele_s', DELAI_HISTORIQUE_S):g} s "
        f"(fraude si score ≥ {meta['seuil_fraude']})",
        f"- **Jeu** : `fraude_v1.json` (sha256 `{meta['jeu_sha256'][:12]}…`), "
        f"{g['n']} cas" + (f", essai limité à {meta['limite']}" if meta["limite"] else ""),
        "- Ce rapport ne contient aucun texte de cas : identifiants, comptes, taux, durées.",
    ]
    if meta.get("source"):
        src = meta["source"]
        out.append(f"- **Rescoré** depuis `{src['rapport']}` (barème {src['bareme']}, "
                   f"sha256 `{src['sha256'][:12]}…`) **sans appel au modèle** : mêmes signaux "
                   "relevés ; latence et statuts sont ceux de la source.")
    out += [
        "",
        "## Résultat global (classe positive : fraude)", "",
        "| | Prédit fraude | Prédit légitime |", "|---|---|---|",
        f"| **Fraude** | {g['vp']} (VP) | {g['fn']} (FN) |",
        f"| **Légitime** | {g['fp']} (FP) | {g['vn']} (VN) |", "",
        f"- Précision **{_f(g['precision'])}**, rappel **{_f(g['rappel'])}**, "
        f"F1 **{_f(g['f1'])}** (cible ≥ {_f(CIBLE_F1)} : "
        + ("**atteinte**" if atteint else "**non atteinte**") + ")",
        f"- Exactitude {_f(g['exactitude'])}", "",
        "## Latence (NFR-06 : < 30 s par message)", "",
        f"- p50 {lat['p50'] / 1000:.1f} s, p95 {lat['p95'] / 1000:.1f} s, "
        f"max {lat['max'] / 1000:.1f} s ; **{lat['hors_budget']}** message(s) hors budget", "",
        "## Statuts dégradés", "",
        f"- Analyse linguistique : {r['statuts']['linguistique']}",
        f"- Signaux techniques : {r['statuts']['technique']}", "",
    ]
    out += _table("Par langue", r["par_langue"])
    out += _table("Par format", r["par_format"])
    out += _table("Par difficulté", r["par_difficulte"])
    out += _table("Par catégorie", r["par_categorie"])
    out += ["## Signaux relevés par classe", ""]
    for label, compte in r["signaux_par_classe"].items():
        out.append(f"- {label} : " + (", ".join(f"{k} {v}" for k, v in compte.items()) or "aucun"))
    out += ["", "## Erreurs (identifiants seulement)", "",
            f"- Faux négatifs ({len(r['faux_negatifs'])}) : "
            + (", ".join(r["faux_negatifs"]) or "aucun"),
            f"- Faux positifs ({len(r['faux_positifs'])}) : "
            + (", ".join(r["faux_positifs"]) or "aucun"), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None, *, options_analyse: dict | None = None,
         analyser: Callable = analyser_message) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--limite", type=int, default=None, help="essai sur les N premiers cas")
    parser.add_argument("--out", type=Path, default=None, help="préfixe des fichiers de rapport")
    parser.add_argument("--modele", default=MODELE_DEFAUT)
    parser.add_argument("--jeu", type=Path, default=DATASET)
    parser.add_argument("--force", action="store_true", help="autorise l'écrasement d'un rapport")
    parser.add_argument("--bareme", choices=sorted(BAREMES), default=BAREME_DEFAUT.version)
    parser.add_argument("--gabarit", choices=sorted(CONFIGS), default=CONFIG_DEFAUT.version,
                        help="gabarit de l'analyse linguistique (fraude_vN.txt)")
    parser.add_argument("--delai-modele", type=float, default=DELAI_LINGUISTIQUE_S,
                        help="délai de l'appel au modèle en secondes (défaut : celui du moteur)")
    parser.add_argument("--rescorer", type=Path, default=None,
                        help="rapport JSON source : rejoue le barème sur ses signaux, sans modèle")
    args = parser.parse_args(argv)
    bareme = BAREMES[args.bareme]

    suffixe_gabarit = "" if args.gabarit == "v1" else f"_gabarit_{args.gabarit}"
    out = args.out or OUT_DEFAUT.with_name(
        f"{OUT_DEFAUT.name}_{args.split}_bareme_{bareme.version.replace('.', '_')}"
        f"{suffixe_gabarit}")
    verifier_destination(out, args.force)  # avant tout appel au modèle
    jeu, brut = charger(args.jeu)
    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d"), "commit": commit(),
        "modele": args.modele, "bareme": bareme.version, "gabarit": args.gabarit,
        "delai_modele_s": args.delai_modele,
        "seuil_fraude": bareme.seuil_fraude, "split": args.split,
        "limite": args.limite, "jeu_sha256": hashlib.sha256(brut).hexdigest(),
        "machine": {"os": f"{platform.system()} {platform.release()}",
                    "python": platform.python_version()},
        "source": None,
    }
    if args.rescorer is not None:
        brut_source = args.rescorer.read_bytes()
        source = json.loads(brut_source)
        if source["meta"]["split"] != args.split:
            raise SystemExit("refus : le rapport source ne porte pas sur la même partie.")
        if source["meta"]["jeu_sha256"] != meta["jeu_sha256"]:
            raise SystemExit("refus : le rapport source a été produit sur un autre jeu.")
        lignes = rescorer(source["cas"], bareme)
        meta.update(modele=source["meta"]["modele"], limite=source["meta"]["limite"],
                    gabarit=source["meta"].get("gabarit", "v1"),
                    delai_modele_s=source["meta"].get("delai_modele_s", DELAI_HISTORIQUE_S),
                    source={"rapport": args.rescorer.name,
                            "sha256": hashlib.sha256(brut_source).hexdigest(),
                            "bareme": source["meta"]["bareme"],
                            "commit": source["meta"]["commit"]})
    else:
        cas = [c for c in jeu["cases"] if c["split"] == args.split]
        if args.limite:
            cas = cas[:args.limite]
        if options_analyse is None and analyser is analyser_message:
            rechauffer(args.modele, CONFIGS[args.gabarit])
        options = {"modele": args.modele, "gabarit": CONFIGS[args.gabarit],
                   "delai_modele_s": args.delai_modele,
                   **(options_analyse or {})}
        lignes = mesurer(cas, analyser=analyser, options=options, bareme=bareme)
    resultats = agreger(lignes)
    out.parent.mkdir(parents=True, exist_ok=True)
    _fichier(out, ".json").write_text(
        json.dumps({"meta": meta, "resultats": resultats, "cas": lignes},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    _fichier(out, ".md").write_text(rapport_md(meta, resultats), encoding="utf-8",
                                    newline="\n")
    g = resultats["global"]
    print(f"{args.split} : n={g['n']} P={g['precision']} R={g['rappel']} F1={g['f1']} "
          f"p95={resultats['latence_ms']['p95']} ms → {out.name}.json/.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
