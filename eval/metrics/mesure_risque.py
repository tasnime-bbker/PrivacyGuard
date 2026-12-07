#!/usr/bin/env python3
"""Mesure du score d'exposition (B5) contre une annotation humaine, sans aucun modèle.

Jeu : `eval/datasets/risque_profils_v1.json` (48 profils fictifs, calibrage 16 /
test 32, paires d'annotation et actions possibles fixées dans le jeu).

Métriques, sur une partie (`--split calibrage|test`) :

- **Accord par paires** : pour chaque paire annotée (« plus exposé : A, B ou égal »),
  le moteur est d'accord si son score global range la paire dans le même sens. Deux
  scores entiers égaux valent « égal ». Publié aussi sans les paires jugées « égal »
  par l'annotateur.
- **Tau-b de Kendall** sur les paires annotées : C = paires concordantes,
  D = discordantes, avec les ex æquo de chaque côté.
  τb = (C − D) / √((n − n_humain_egal) × (n − n_moteur_egal)).
- **Première action, top-1 et top-3** : l'action choisie par l'annotateur est-elle
  la première, ou dans les trois premières, du plan d'action du moteur ?
- **Kappa de Cohen** entre l'annotateur principal et le second, sur les paires
  communes (3 étiquettes : A, B, égal).

Le rapport ne contient aucun texte de profil : identifiants, comptes et taux. Le
script refuse d'écraser un rapport sans `--force`.

**Contrôle des jumeaux** (`--jumeaux`, sans annotation humaine) : sur les 8 paires
jumelles du jeu (les deux parties), le sens donné par le moteur est comparé au sens
attendu écrit dans le jeu (`jumeau.sens_attendu`, fixé avant tout calcul).

- Critère : le **score global entier** de A et de B, comparé par `sens_moteur`
  (« A », « B » ou « egal »). Le sens attendu se lit au début du texte :
  « B plus exposé » → B, « B moins exposé » → A, « égal » → egal.
- Information secondaire, sans effet sur l'accord : la somme des parts (S au
  centième), pour voir le sens d'un écart trop petit pour changer l'entier.
- C'est un **contrôle de cohérence conçu par l'auteur du barème**, pas une
  validation humaine : il vérifie que le moteur réagit dans le sens prévu à un
  facteur isolé.

    python eval/metrics/mesure_risque.py --jumeaux

Depuis la racine du dépôt (après la validation de l'annotation) :

    python eval/metrics/mesure_risque.py --split calibrage \
        --annotations eval/datasets/risque_annotation_v1.csv \
        --actions eval/datasets/risque_annotation_action_v1.csv \
        [--second eval/datasets/risque_annotation_v1_second.csv]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.contracts_models import (  # noqa: E402
    CaptureMode,
    Finding,
    FindingStatus,
    PersonaAttributeKind,
    RiskAssessment,
)
from app.risk.bareme_exposition import (  # noqa: E402
    ACTIONS,
    BAREME_EXPOSITION_V1,
)

JEU_DEFAUT = ROOT / "eval" / "datasets" / "risque_profils_v1.json"
ETIQUETTES = ("A", "B", "egal")
_NORMALISE = {"a": "A", "b": "B", "egal": "egal", "égal": "egal", "=": "egal",
              "egale": "egal", "égale": "egal"}


# --- Jeu ----------------------------------------------------------------------------------
def charger_jeu(chemin: Path) -> dict:
    return json.loads(chemin.read_text(encoding="utf-8"))


def entrees_du_profil(profil: Mapping):
    """(entrées du moteur, types persona ou None) pour un profil du jeu.

    Comme la fiche persona de B4, seules les trouvailles confirmées apportent des
    types. Sans fiche (`fiche_persona` faux), le moteur reçoit `None`.
    """
    from app.risk import EntreeRisque

    entrees = []
    types: dict[str, frozenset[PersonaAttributeKind]] = {}
    for t in profil["trouvailles"]:
        finding = Finding.model_validate_json(json.dumps(t["finding"]))
        date = None if t["publiee_le"] is None else datetime.fromisoformat(t["publiee_le"])
        entrees.append(EntreeRisque(finding=finding, publiee_le=date, indexee=t["indexee"]))
        if finding.status == FindingStatus.confirmed:
            types[finding.id] = frozenset(PersonaAttributeKind(k) for k in t["types_persona"])
    return entrees, (types if profil["fiche_persona"] else None)


def _visibilite(t: Mapping) -> float:
    mode = CaptureMode(t["finding"]["source"]["mode"])
    if t["indexee"] and mode == CaptureMode.public_page:
        return BAREME_EXPOSITION_V1.visibilite_indexee
    return BAREME_EXPOSITION_V1.visibilite_par_mode[mode]


def _retenue(t: Mapping) -> bool:
    f = t["finding"]
    return (FindingStatus(f["status"]) in BAREME_EXPOSITION_V1.statuts_retenus
            and f["er"]["probability"] >= BAREME_EXPOSITION_V1.seuil_er)


def actions_possibles(profil: Mapping) -> list[dict]:
    """Actions applicables (règles du barème), SANS gain : `a1`, `a2`… dans l'ordre fixe.

    Ordre : trouvailles dans l'ordre du profil, puis codes dans l'ordre du barème.
    Aucune évaluation du moteur n'est faite ici.
    """
    sortie = []
    for t in profil["trouvailles"]:
        if not _retenue(t):
            continue
        type_categorie = BAREME_EXPOSITION_V1.type_par_categorie[
            Finding.model_validate_json(json.dumps(t["finding"])).category]
        types = {type_categorie} | {BAREME_EXPOSITION_V1.type_par_attribut[
            PersonaAttributeKind(k)] for k in t["types_persona"]}
        mode = CaptureMode(t["finding"]["source"]["mode"])
        for code, regle in ACTIONS.items():
            if (regle.si_types & types or mode in regle.si_modes
                    or (regle.si_visibilite is not None
                        and _visibilite(t) == regle.si_visibilite)):
                sortie.append({"id": f"a{len(sortie) + 1}", "code": code.value,
                               "finding_id": t["finding"]["id"]})
    return sortie


# --- Annotations ---------------------------------------------------------------------------
def _lire_csv(chemin: Path) -> list[dict[str, str]]:
    texte = chemin.read_text(encoding="utf-8-sig")
    dialecte = csv.Sniffer().sniff(texte.splitlines()[0], delimiters=";,")
    return list(csv.DictReader(io.StringIO(texte), dialect=dialecte))


def normaliser(valeur: str) -> str:
    cle = valeur.strip().lower()
    if cle not in _NORMALISE:
        raise ValueError(f"étiquette invalide : {valeur!r} (attendu A, B ou egal)")
    return _NORMALISE[cle]


def lire_paires(chemin: Path, colonne: str = "plus_expose") -> dict[str, str]:
    """id_paire -> A | B | egal. Refuse une case vide ou une étiquette inconnue."""
    sortie = {}
    for ligne in _lire_csv(chemin):
        pid = ligne["id_paire"].strip()
        if not ligne.get(colonne, "").strip():
            raise ValueError(f"paire {pid} non annotée")
        sortie[pid] = normaliser(ligne[colonne])
    return sortie


def lire_actions(chemin: Path, colonne: str = "premiere_action") -> dict[str, str]:
    """id_profil -> id d'action (`a1`…). Refuse une case vide."""
    sortie = {}
    for ligne in _lire_csv(chemin):
        pid = ligne["id_profil"].strip()
        valeur = ligne.get(colonne, "").strip().lower()
        if not valeur:
            raise ValueError(f"profil {pid} sans première action")
        sortie[pid] = valeur
    return sortie


# --- Métriques ------------------------------------------------------------------------------
def sens_moteur(score_a: int, score_b: int) -> str:
    return "A" if score_a > score_b else "B" if score_b > score_a else "egal"


def _signe(etiquette: str) -> int:
    return {"A": 1, "B": -1, "egal": 0}[etiquette]


def accord_paires(humain: Mapping[str, str], moteur: Mapping[str, str]) -> dict:
    ids = sorted(humain)
    accords = sum(1 for i in ids if humain[i] == moteur[i])
    sans_egal = [i for i in ids if humain[i] != "egal"]
    accords_sans_egal = sum(1 for i in sans_egal if humain[i] == moteur[i])
    return {
        "n": len(ids), "accords": accords,
        "taux": round(accords / len(ids), 4) if ids else None,
        "n_sans_egal": len(sans_egal), "accords_sans_egal": accords_sans_egal,
        "taux_sans_egal": (round(accords_sans_egal / len(sans_egal), 4)
                           if sans_egal else None),
        "desaccords": [i for i in ids if humain[i] != moteur[i]],
    }


def tau_b(humain: Mapping[str, str], moteur: Mapping[str, str]) -> float | None:
    ids = sorted(humain)
    n = len(ids)
    produits = [_signe(humain[i]) * _signe(moteur[i]) for i in ids]
    concordantes = sum(1 for p in produits if p > 0)
    discordantes = sum(1 for p in produits if p < 0)
    egal_h = sum(1 for i in ids if humain[i] == "egal")
    egal_m = sum(1 for i in ids if moteur[i] == "egal")
    denominateur = math.sqrt((n - egal_h) * (n - egal_m))
    return None if denominateur == 0 else round((concordantes - discordantes) / denominateur, 4)


def top_k(choix: Mapping[str, str], classements: Mapping[str, Sequence[str]], k: int) -> dict:
    ids = sorted(choix)
    reussis = [i for i in ids if choix[i] in list(classements.get(i, ()))[:k]]
    return {"n": len(ids), "reussis": len(reussis),
            "taux": round(len(reussis) / len(ids), 4) if ids else None}


def kappa_cohen(premier: Mapping[str, str], second: Mapping[str, str]) -> dict:
    ids = sorted(set(premier) & set(second))
    n = len(ids)
    if n == 0:
        return {"n": 0, "accord_observe": None, "kappa": None}
    observe = sum(1 for i in ids if premier[i] == second[i]) / n
    attendu = sum((sum(1 for i in ids if premier[i] == e) / n)
                  * (sum(1 for i in ids if second[i] == e) / n) for e in ETIQUETTES)
    kappa = None if attendu == 1 else round((observe - attendu) / (1 - attendu), 4)
    return {"n": n, "accord_observe": round(observe, 4), "kappa": kappa}


# --- Mesure -----------------------------------------------------------------------------------
def evaluer_profil(profil: Mapping, horloge: datetime) -> RiskAssessment:
    from app.risk import evaluer_risque

    entrees, types = entrees_du_profil(profil)
    return evaluer_risque(profil["user_id"], entrees, types_persona=types,
                          horloge=lambda: horloge)


def classement_actions(profil: Mapping, evaluation: RiskAssessment) -> list[str]:
    """Plan d'action du moteur, traduit en ids `a1`… de la feuille d'annotation."""
    ids = {(a["code"], a["finding_id"]): a["id"] for a in profil["actions_possibles"]}
    return [ids[(a.code.value, a.finding_ids[0])] for a in evaluation.actions]


def mesurer(jeu: Mapping, split: str, annotations: Mapping[str, str],
            actions: Mapping[str, str] | None = None,
            second: Mapping[str, str] | None = None) -> dict:
    if split not in ("calibrage", "test"):
        raise ValueError("split : calibrage ou test")
    horloge = datetime.fromisoformat(jeu["horloge"])
    profils = {p["id"]: p for p in jeu["profils"]}
    paires = [p for p in jeu["paires"] if p["split"] == split]
    manquantes = sorted({p["id"] for p in paires} - set(annotations))
    if manquantes:
        raise ValueError(f"{len(manquantes)} paires de la partie {split} non annotées")
    utiles = {p["id"] for p in paires}
    evaluations = {pid: evaluer_profil(p, horloge) for pid, p in profils.items()
                   if p["split"] == split}
    scores = {pid: e.global_score for pid, e in evaluations.items()}
    moteur = {p["id"]: sens_moteur(scores[p["a"]], scores[p["b"]]) for p in paires}
    humain = {i: annotations[i] for i in utiles}
    jumeaux = {p["id"] for p in paires if p["jumeaux"]}
    rapport = {
        "jeu": jeu["version"], "bareme": jeu["bareme_cible"], "split": split,
        "profils": len(evaluations), "paires": len(paires),
        "accord_paires": accord_paires(humain, moteur),
        "accord_paires_jumeaux": accord_paires(
            {i: humain[i] for i in jumeaux}, {i: moteur[i] for i in jumeaux}),
        "tau_b": tau_b(humain, moteur),
        "scores": dict(sorted(scores.items())),
        "statuts": dict(sorted((pid, e.status.value) for pid, e in evaluations.items())),
    }
    if actions is not None:
        classements = {pid: classement_actions(profils[pid], e)
                       for pid, e in evaluations.items()}
        choix = {pid: actions[pid] for pid in evaluations if pid in actions}
        rapport["action_top1"] = top_k(choix, classements, 1)
        rapport["action_top3"] = top_k(choix, classements, 3)
        rapport["profils_une_seule_action"] = sorted(
            pid for pid in evaluations if len(profils[pid]["actions_possibles"]) == 1)
    if second is not None:
        rapport["kappa_cohen"] = kappa_cohen(humain, {i: v for i, v in second.items()
                                                       if i in utiles})
    return rapport


# --- Contrôle des jumeaux -------------------------------------------------------------------
def sens_attendu(texte: str) -> str:
    """« B plus exposé… » → B ; « B moins exposé… » → A ; « égal… » → egal."""
    debut = texte.strip().lower()
    if debut.startswith("b plus"):
        return "B"
    if debut.startswith("b moins"):
        return "A"
    if debut.startswith(("égal", "egal")):
        return "egal"
    raise ValueError(f"sens attendu illisible : {texte[:20]!r}")


def controle_jumeaux(jeu: Mapping) -> dict:
    """Sens du moteur contre sens attendu, sur chaque paire jumelle (rôle A, puis B)."""
    horloge = datetime.fromisoformat(jeu["horloge"])
    profils = {p["id"]: p for p in jeu["profils"]}
    paires = []
    for a in sorted((p for p in jeu["profils"] if p["jumeau"] and p["jumeau"]["role"] == "A"),
                    key=lambda p: p["id"]):
        b = profils[a["jumeau"]["avec"]]
        ea, eb = evaluer_profil(a, horloge), evaluer_profil(b, horloge)
        attendu = sens_attendu(a["jumeau"]["sens_attendu"])
        moteur = sens_moteur(ea.global_score, eb.global_score)
        paires.append({
            "facteur": a["jumeau"]["facteur"], "a": a["id"], "b": b["id"],
            "split": a["split"], "attendu": attendu, "moteur": moteur,
            "accord": attendu == moteur,
            "score_a": ea.global_score, "score_b": eb.global_score,
            "parts_a": round(sum(c.points for c in ea.contributions), 2),
            "parts_b": round(sum(c.points for c in eb.contributions), 2),
            "statut_a": ea.status.value, "statut_b": eb.status.value,
        })
    accords = sum(p["accord"] for p in paires)
    return {"controle": "jumeaux", "jeu": jeu["version"], "bareme": jeu["bareme_cible"],
            "nature": "contrôle de cohérence conçu par l'auteur, pas une validation humaine",
            "critere": "score global entier ; sens attendu fixé dans le jeu avant tout calcul",
            "n": len(paires), "accords": accords,
            "desaccords": [p["facteur"] for p in paires if not p["accord"]],
            "paires": paires}


def _markdown_jumeaux(r: dict) -> str:
    lignes = [
        f"# Contrôle des paires jumelles — {r['jeu']}", "",
        f"Barème : `{r['bareme']}`. **{r['nature'].capitalize()}.** Critère : "
        f"{r['critere']}.", "",
        f"**Résultat : {r['accords']} / {r['n']} paires dans le sens attendu.**", "",
        "| Facteur | Paire | Partie | Attendu | Moteur | Scores A / B | Parts A / B "
        "| Statuts A / B | Accord |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for p in r["paires"]:
        lignes.append(
            f"| {p['facteur']} | {p['a']} / {p['b']} | {p['split']} | {p['attendu']} | "
            f"{p['moteur']} | {p['score_a']} / {p['score_b']} | {p['parts_a']} / "
            f"{p['parts_b']} | {p['statut_a']} / {p['statut_b']} | "
            f"{'oui' if p['accord'] else '**non**'} |")
    lignes += ["", f"Désaccords : {', '.join(r['desaccords']) or 'aucun'}.", ""]
    return "\n".join(lignes)


def ecrire_rapport(rapport: dict, prefixe: Path, force: bool = False) -> list[Path]:
    chemins = [prefixe.with_suffix(".json"), prefixe.with_suffix(".md")]
    if not force and any(c.exists() for c in chemins):
        raise FileExistsError("rapport existant : utiliser --force pour l'écraser")
    chemins[0].write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8", newline="\n")
    texte = _markdown_jumeaux(rapport) if rapport.get("controle") == "jumeaux" else (
        _markdown(rapport))
    chemins[1].write_text(texte, encoding="utf-8", newline="\n")
    return chemins


def _taux(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:.3f}"


def _markdown(r: dict) -> str:
    a = r["accord_paires"]
    lignes = [
        f"# Mesure du score d'exposition — {r['jeu']}, partie {r['split']}", "",
        f"Barème : `{r['bareme']}`. Profils : {r['profils']}. Paires annotées : {r['paires']}.",
        "", "| Mesure | Valeur |", "|---|---|",
        f"| Accord par paires | {a['accords']} / {a['n']} ({_taux(a['taux'])}) |",
        f"| Accord sans les « égal » humains | {a['accords_sans_egal']} / {a['n_sans_egal']}"
        f" ({_taux(a['taux_sans_egal'])}) |",
        f"| Accord sur les paires jumelles | {r['accord_paires_jumeaux']['accords']} / "
        f"{r['accord_paires_jumeaux']['n']} |",
        f"| Tau-b de Kendall | {_taux(r['tau_b'])} |",
    ]
    if "action_top1" in r:
        lignes += [f"| Première action, top-1 | {r['action_top1']['reussis']} / "
                   f"{r['action_top1']['n']} ({_taux(r['action_top1']['taux'])}) |",
                   f"| Première action, top-3 | {r['action_top3']['reussis']} / "
                   f"{r['action_top3']['n']} ({_taux(r['action_top3']['taux'])}) |"]
    if "kappa_cohen" in r:
        k = r["kappa_cohen"]
        lignes.append(f"| Kappa de Cohen (n = {k['n']}) | {_taux(k['kappa'])} |")
    lignes += ["", f"Paires en désaccord : {', '.join(a['desaccords']) or 'aucune'}.", ""]
    return "\n".join(lignes)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--jumeaux", action="store_true",
                        help="contrôle des paires jumelles, sans annotation humaine")
    parser.add_argument("--split", choices=["calibrage", "test"])
    parser.add_argument("--jeu", type=Path, default=JEU_DEFAUT)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--actions", type=Path)
    parser.add_argument("--second", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)
    jeu = charger_jeu(args.jeu)
    if args.jumeaux:
        prefixe = args.out or ROOT / "eval" / "reports" / "resultats_risque_v1_jumeaux"
        for chemin in ecrire_rapport(controle_jumeaux(jeu), prefixe, args.force):
            print(f"écrit : {chemin}")
        return 0
    if args.split is None or args.annotations is None:
        parser.error("--split et --annotations sont obligatoires (sauf avec --jumeaux)")
    rapport = mesurer(
        jeu, args.split, lire_paires(args.annotations),
        lire_actions(args.actions) if args.actions else None,
        lire_paires(args.second) if args.second else None)
    prefixe = args.out or ROOT / "eval" / "reports" / f"resultats_risque_v1_{args.split}"
    for chemin in ecrire_rapport(rapport, prefixe, args.force):
        print(f"écrit : {chemin}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
