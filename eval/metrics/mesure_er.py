#!/usr/bin/env python3
"""Évaluation du barème de résolution d'entité (chantier B3) sur les fixtures.

Pour l'utilisateur déclaré `user_0001`, on passe les 220 captures étiquetées au barème
(`app.er.resoudre_entite`) et on compare la **décision** (confirmé / à revoir / rejeté)
à la **vérité terrain** (`concerns` : user / homonym). **Aucun modèle**, entièrement
déterministe.

Le rapport met en avant les deux chiffres qui décident de l'utilité du barème :
  - les **fausses confirmations sur homonymes** (l'erreur coûteuse — doit rester ~0) ;
  - la **taille de la bande « à revoir »** (la charge humaine — si elle avale la moitié
    des vrais signalements, l'utilisateur valide tout sans lire et l'automatisation ne
    vaut plus rien ; on rediscutera alors les poids).

Le score est un SCORE BORNÉ (somme de poids plafonnée à 1), pas une probabilité calibrée.

Usage (depuis la racine du dépôt) :
    python eval/metrics/mesure_er.py
    python eval/metrics/mesure_er.py --limit 20     # essai rapide

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

# La sortie doit accepter l'UTF-8 quel que soit l'encodage de la console (Windows).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.contracts_models import RawCapture  # noqa: E402
from app.er import ProfilUtilisateur, resoudre_entite  # noqa: E402
from app.er.normalisation import normaliser_telephone  # noqa: E402

FIXTURES = ROOT / "fixtures"
IDENTITE_CIBLE = FIXTURES / "identities" / "user_0001.json"
CAPTURES = FIXTURES / "captures"

DECISIONS = ["confirme", "a_revoir", "rejete"]
CONCERNS = ["user", "homonym"]


def charger_profil(chemin: Path) -> ProfilUtilisateur:
    """Construit le profil de l'utilisateur cible depuis son identité synthétique.

    On lit directement l'identité (plus riche que les seuls `verified_identifiers` :
    adresse précise, graphie arabe de la ville) pour donner au barème toutes ses
    valeurs de référence.
    """
    ident = json.loads(chemin.read_text(encoding="utf-8"))
    phones = {
        n for n in (normaliser_telephone(v) for v in ident["phone"]["formats"].values())
        if n is not None
    }
    return ProfilUtilisateur(
        user_id=ident["id"],
        emails=frozenset(ident["emails"]),
        phones=frozenset(phones),
        handles=frozenset(ident["handles"]),
        cities=frozenset({ident["city"]["latin"], ident["city"]["ar"]}),
        employers=frozenset({ident["employer"]}),
        schools=frozenset({ident["school"]}),
        names=frozenset([*ident["name"]["latin"], ident["name"]["ar"], *ident["name"]["arabizi"]]),
        addresses=frozenset({ident["address"]["fr"], ident["address"]["ar"]}),
    )


def charger_paires(limit: int | None) -> list[tuple[RawCapture, dict]]:
    """Charge les paires (capture, vérité terrain), triées par identifiant."""
    paires: list[tuple[RawCapture, dict]] = []
    for chemin in sorted(CAPTURES.glob("cap_*.json")):
        if chemin.name.endswith(".truth.json"):
            continue
        capture = RawCapture.model_validate_json(chemin.read_text(encoding="utf-8"))
        truth = json.loads(chemin.with_suffix(".truth.json").read_text(encoding="utf-8"))
        paires.append((capture, truth))
    return paires[:limit] if limit else paires


def pct(numerator: int, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 1) if denominator else 0.0


def evaluate(paires: list[tuple[RawCapture, dict]], profil: ProfilUtilisateur) -> dict:
    """Décide chaque capture et croise avec la vérité terrain."""
    confusion = {c: dict.fromkeys(DECISIONS, 0) for c in CONCERNS}
    # Fréquence d'allumage de chaque critère, séparée par classe de vérité.
    criteres_par_concern: dict[str, dict[str, int]] = {c: defaultdict(int) for c in CONCERNS}
    totaux_concern = dict.fromkeys(CONCERNS, 0)

    for capture, truth in paires:
        concerns = truth["concerns"]
        if concerns not in confusion:
            continue
        resultat = resoudre_entite(capture, profil)
        confusion[concerns][resultat.decision.value] += 1
        totaux_concern[concerns] += 1
        for nom in resultat.er.signals:
            criteres_par_concern[concerns][nom] += 1

    # Chiffres de tête.
    faux_confirmes = confusion["homonym"]["confirme"]
    a_revoir_total = sum(confusion[c]["a_revoir"] for c in CONCERNS)
    user_total = totaux_concern["user"]
    homonym_total = totaux_concern["homonym"]

    return {
        "n_paires": len(paires),
        "totaux_concern": totaux_concern,
        "confusion": confusion,
        "criteres_par_concern": {c: dict(v) for c, v in criteres_par_concern.items()},
        "chiffres_cles": {
            "faux_confirmes_homonymes": faux_confirmes,
            "a_revoir_total": a_revoir_total,
            "a_revoir_pct": pct(a_revoir_total, len(paires)),
            "user_confirmes": confusion["user"]["confirme"],
            "user_a_revoir": confusion["user"]["a_revoir"],
            "user_rejetes_a_tort": confusion["user"]["rejete"],
            "user_non_perdus_pct": pct(
                confusion["user"]["confirme"] + confusion["user"]["a_revoir"], user_total
            ),
            "homonymes_rejetes": confusion["homonym"]["rejete"],
            "homonymes_a_revoir": confusion["homonym"]["a_revoir"],
            "homonymes_rejetes_pct": pct(confusion["homonym"]["rejete"], homonym_total),
        },
    }


def _table_confusion(confusion: dict) -> list[str]:
    entetes = ["vérité \\ décision", *DECISIONS, "total"]
    lignes = ["| " + " | ".join(entetes) + " |", "|" + "---|" * len(entetes)]
    for concern in CONCERNS:
        cellules = [str(confusion[concern][d]) for d in DECISIONS]
        total = sum(confusion[concern].values())
        lignes.append(f"| **{concern}** | " + " | ".join(cellules) + f" | {total} |")
    return lignes


def markdown_report(results: dict, meta: dict) -> str:
    cle = results["chiffres_cles"]
    lignes = [
        "# Résolution d'entité — PrivacyGuard, chantier B3",
        "",
        f"- Date : {meta['date']}",
        "- Utilisateur déclaré : `user_0001` (cible) ; cinq homonymes du même nom",
        f"- Fixtures : `{meta['fixtures']}` — {results['n_paires']} paires (capture, utilisateur)",
        "- Méthode : **barème pondéré explicite, aucun modèle** ; décision déterministe",
        "",
        "> **Score borné, pas probabilité.** Le score est une somme de poids plafonnée à "
        "1,0 ; il n'est calibré sur rien. 0,80 ne veut pas dire « 80 % de chances ».",
        "",
        "## Les deux chiffres qui décident de l'utilité du barème",
        "",
        f"- **Fausses confirmations sur homonymes : {cle['faux_confirmes_homonymes']}** "
        "(l'erreur coûteuse — une confirmation à tort peut viser les données d'un tiers ; "
        "doit rester à 0).",
        f"- **Bande « à revoir » : {cle['a_revoir_total']} / {results['n_paires']} "
        f"({cle['a_revoir_pct']} %)** — la charge humaine. Si elle avale la moitié des "
        "vrais signalements, l'utilisateur valide sans lire ; on rediscutera les poids.",
        "",
        "## Matrice vérité × décision",
        "",
        "Lignes = vérité terrain (`concerns`) ; colonnes = décision du barème.",
        "",
    ]
    lignes += _table_confusion(results["confusion"])
    lignes += [
        "",
        "## Vrais utilisateurs (`concerns = user`)",
        "",
        f"- Confirmés automatiquement : **{cle['user_confirmes']}**.",
        f"- Soumis à l'utilisateur (« à revoir ») : **{cle['user_a_revoir']}**.",
        f"- **Rejetés à tort : {cle['user_rejetes_a_tort']}** (perte de rappel : un vrai "
        "signalement écarté).",
        f"- Non perdus (confirmés ou à revoir) : **{cle['user_non_perdus_pct']} %**.",
        "",
        "## Homonymes (`concerns = homonym`)",
        "",
        f"- Correctement rejetés : **{cle['homonymes_rejetes']}** "
        f"({cle['homonymes_rejetes_pct']} %).",
        f"- Envoyés en « à revoir » : **{cle['homonymes_a_revoir']}** (charge humaine, "
        "mais pas une action à tort).",
        f"- **Confirmés à tort : {cle['faux_confirmes_homonymes']}**.",
        "",
        "## Critères allumés, par classe de vérité",
        "",
        "Combien de captures allument chaque critère, selon qu'elles concernent le vrai "
        "utilisateur ou un homonyme. Un critère fort doit s'allumer surtout chez `user`.",
        "",
        "| Critère | chez `user` | chez `homonym` |",
        "|---|---:|---:|",
    ]
    criteres = results["criteres_par_concern"]
    noms = sorted({*criteres["user"], *criteres["homonym"]})
    for nom in noms:
        lignes.append(f"| {nom} | {criteres['user'].get(nom, 0)} | {criteres['homonym'].get(nom, 0)} |")

    lignes += [
        "",
        "## Portée et limites",
        "",
        "- Données **synthétiques** ; un **seul nom partagé** (« Sahar Bougares »). On "
        "mesure la désambiguïsation sur ce nom, pas la variété onomastique.",
        "- Les poids sont **posés par raisonnement** puis évalués ici ; ils ne sont pas "
        "ajustés automatiquement. Tout changement de poids est une décision documentée.",
        "- Chiffre indicatif d'un **barème**, pas d'un modèle : à confronter plus tard à "
        "des **données réelles** (voir ADR-0007).",
        "",
    ]
    return "\n".join(lignes)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="n'évaluer que les N premières captures (essai rapide)")
    parser.add_argument("--out", default=str(ROOT / "eval" / "reports" / "resultats_er_v1"))
    args = parser.parse_args(argv)

    profil = charger_profil(IDENTITE_CIBLE)
    paires = charger_paires(args.limit)
    print(f"Résolution d'entité sur {len(paires)} captures (barème, sans modèle)…", flush=True)

    results = evaluate(paires, profil)
    meta = {"date": time.strftime("%Y-%m-%d %H:%M"), "fixtures": FIXTURES.name}
    report = markdown_report(results, meta)

    out_json = Path(f"{args.out}.json")
    out_md = Path(f"{args.out}.md")
    out_json.write_text(
        json.dumps({"meta": meta, "resultats": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    out_md.write_text(report + "\n", encoding="utf-8")

    print("\n" + report)
    print(f"\nRapport : {out_md}  |  données brutes : {out_json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
