#!/usr/bin/env python3
"""Mesure de la classification des signalements (chantier B2).

Pour chaque cas du jeu de données (par défaut `eval/datasets/cases_classification_v2.json`) :
  1. on MASQUE le texte (le classifieur ne voit jamais de PII en clair : le masquage
     est en amont — ici avec des identifiants vides, donc tout jeton est `<OTHER_…>`) ;
  2. on en construit un `MaskedDocument` ;
  3. on appelle `classifier_signalement` et on compare la catégorie obtenue à
     `expected_category`.

Le jeu v2 distingue des cas **clairs** et des cas **ambigus** (`"ambigu": true` +
`"frontiere"`). Le rapport sépare les deux :
  - la **justesse sur cas clairs** est le chiffre de tête (performance quand la
    catégorie ne fait pas débat) ;
  - les **cas ambigus** sont rapportés à part, frontière par frontière : on y lit
    de quel côté d'une frontière le modèle penche, pas une réussite ou un échec.

Publie, en Markdown et en JSON dans `eval/reports/` :
  - la justesse sur cas clairs : globale, par catégorie, par langue ;
  - l'accord des cas ambigus avec l'étiquette défendable, détaillé par frontière ;
  - le taux de repli et la répartition des motifs (erreur de passerelle vs catégorie inconnue) ;
  - la latence de classification : médiane et 95e centile ;
  - la MATRICE DE CONFUSION (réel x prédit) sur l'ensemble des cas — le livrable le
    plus utile pour décider s'il faut corriger le gabarit ou revoir une définition ;
  - la liste des erreurs sur cas clairs, pour les corriger.

Ollama doit tourner (le classifieur appelle le modèle local). Modèles de masquage
chargés depuis le cache, sans accès réseau.

Usage :
    python eval/metrics/mesure_classification.py
    python eval/metrics/mesure_classification.py --limit 5          # essai rapide
    python eval/metrics/mesure_classification.py --modele qwen2.5:7b
    python eval/metrics/mesure_classification.py --dataset eval/datasets/cases_classification_v1.json
    python eval/metrics/mesure_classification.py --no-gliner    # masquage sans GLiNER

Par défaut le masquage active GLiNER (comme en production). `--no-gliner` le
désactive : utile quand le chargement natif de GLiNER plante. Le rapport signale
alors l'écart et sa réserve (voir `eval/README.md`).

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

# Variables natives posées AVANT tout import des bibliothèques lourdes (masquage).
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# La sortie standard doit accepter l'UTF-8 quel que soit l'encodage de la console
# (le rapport contient des accents et « ≥ »), sinon un print ou une redirection casse
# sur Windows. Sans effet là où la sortie est déjà en UTF-8.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import ValidationError  # noqa: E402

from app.classification import GABARIT, classifier_signalement  # noqa: E402
from app.contracts_models import MaskedDocument  # noqa: E402
from app.masking import mask  # noqa: E402

# Ordre figé des catégories, pour les tableaux et la matrice de confusion.
CATEGORIES = ["contact", "old_account", "leaked_password", "identity", "photo", "other"]
DATASET_DEFAUT = ROOT / "eval" / "datasets" / "cases_classification_v2.json"

# Budget de production (classifier_signalement : 25 s, sans reprise). Ici, la MESURE
# de qualité utilise un délai généreux pour qu'un modèle lent ne masque pas la
# justesse ; on compte à part les cas qui dépasseraient ce budget en production.
BUDGET_PRODUCTION_S = 25.0


def load_cases(dataset: Path, limit: int | None) -> list[dict]:
    """Lit le jeu de cas (id, lang, expected_category, text, [ambigu], [frontiere])."""
    cases = json.loads(dataset.read_text(encoding="utf-8"))
    return cases[:limit] if limit else cases


def pct(numerator: int, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 1) if denominator else 0.0


def _percentile(values: list[float], p: float) -> float:
    """Centile simple (plus proche rang), robuste pour un petit échantillon."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(p / 100.0 * len(ordered)) - 1)
    return round(ordered[index], 3)


def _rechauffer(modele: str, delai_s: float) -> None:
    """Charge le modèle dans Ollama (premier appel à froid), HORS mesure.

    Le premier appel paie le chargement du modèle en mémoire (plusieurs dizaines de
    secondes) : le compter fausserait la latence et provoquerait des replis de
    démarrage. On l'absorbe ici, sur un document factice sans PII.

    Réchauffement durci : si ce premier appel échoue (serveur encore froid → repli),
    on refait UN SEUL essai, sans boucle — le but est seulement de charger le modèle
    avant la mesure.
    """
    factice = MaskedDocument(
        text="Signalement de vérification du service.",
        tokens=[], source_capture_id="cap_rechauffe", lang="fr",
    )
    resultat = classifier_signalement(factice, modele=modele, delai_s=delai_s)
    if resultat.repli:
        classifier_signalement(factice, modele=modele, delai_s=delai_s)


def evaluate(cases: list[dict], modele: str, delai_s: float, use_gliner: bool) -> dict:
    """Masque, classe et compare chaque cas ; agrège les métriques demandées.

    Les cas CLAIRS alimentent la justesse de tête (globale, par catégorie, par
    langue). Les cas AMBIGUS sont suivis à part (accord avec l'étiquette défendable,
    par frontière) : un désaccord y est un signal de frontière, pas une erreur.
    La matrice de confusion et la latence couvrent TOUS les cas classés.
    """
    by_cat = defaultdict(lambda: {"found": 0, "total": 0})     # cas clairs seulement
    by_lang = defaultdict(lambda: {"found": 0, "total": 0})    # cas clairs seulement
    confusion = {reel: dict.fromkeys(CATEGORIES, 0) for reel in CATEGORIES}
    latences: list[float] = []
    repli_motifs = {"erreur_passerelle": 0, "categorie_inconnue": 0}
    clairs_found = 0
    clairs_total = 0
    ambigus_found = 0   # accord avec l'étiquette défendable
    ambigus_total = 0
    cas_ambigus: list[dict] = []
    repli_total = 0
    masquage_echecs: list[dict] = []
    erreurs_clairs: list[dict] = []

    print("Réchauffement du modèle (hors mesure)…", flush=True)
    _rechauffer(modele, delai_s)

    for case in cases:
        lang = case["lang"]
        expected = case["expected_category"]
        ambigu = bool(case.get("ambigu"))

        # (1) masquage : identifiants vides -> aucun « user », mais e-mails/téléphones/
        #     noms sont tout de même masqués par les couches génériques.
        masked_text, mapping = mask(case["text"], [], lang=lang, use_gliner=use_gliner)
        try:
            document = MaskedDocument(
                text=masked_text,
                tokens=list(mapping),
                source_capture_id=case["id"],
                lang=lang,
            )
        except ValidationError:
            # Le masquage a laissé une donnée en clair : c'est un défaut de MASQUAGE,
            # pas du classifieur. On le signale et on exclut le cas de la justesse.
            masquage_echecs.append({"id": case["id"], "lang": lang, "expected": expected})
            continue

        # (2) classification, chronométrée seule (la latence du masquage n'en est pas).
        started = time.perf_counter()
        resultat = classifier_signalement(document, modele=modele, delai_s=delai_s)
        latences.append(time.perf_counter() - started)

        obtenu = resultat.categorie.value
        if obtenu in confusion[expected]:
            confusion[expected][obtenu] += 1
        if resultat.repli:
            repli_total += 1
            if resultat.raison and resultat.raison.startswith("catégorie inconnue"):
                repli_motifs["categorie_inconnue"] += 1
            else:
                repli_motifs["erreur_passerelle"] += 1

        accord = obtenu == expected
        if ambigu:
            ambigus_total += 1
            if accord:
                ambigus_found += 1
            cas_ambigus.append({
                "id": case["id"], "lang": lang, "frontiere": case.get("frontiere", ""),
                "expected": expected, "obtenu": obtenu, "accord": accord,
                "repli": resultat.repli, "raison": resultat.raison,
            })
        else:
            clairs_total += 1
            by_cat[expected]["total"] += 1
            by_lang[lang]["total"] += 1
            if accord:
                clairs_found += 1
                by_cat[expected]["found"] += 1
                by_lang[lang]["found"] += 1
            else:
                erreurs_clairs.append({
                    "id": case["id"], "lang": lang, "expected": expected,
                    "obtenu": obtenu, "repli": resultat.repli, "raison": resultat.raison,
                })

    classifies = len(cases) - len(masquage_echecs)
    return {
        "modele": modele,
        "n_cas": len(cases),
        "n_classifies": classifies,
        "masquage_echecs": masquage_echecs,
        "justesse_cas_clairs": {"found": clairs_found, "total": clairs_total,
                                "pct": pct(clairs_found, clairs_total)},
        "justesse_cas_ambigus": {"found": ambigus_found, "total": ambigus_total,
                                 "pct": pct(ambigus_found, ambigus_total)},
        "justesse_par_categorie": {
            cat: {**by_cat[cat], "pct": pct(by_cat[cat]["found"], by_cat[cat]["total"])}
            for cat in CATEGORIES if cat in by_cat
        },
        "justesse_par_langue": {
            lang: {**v, "pct": pct(v["found"], v["total"])}
            for lang, v in sorted(by_lang.items())
        },
        "cas_ambigus": cas_ambigus,
        "repli": {
            "total": repli_total,
            "pct": pct(repli_total, classifies),
            "motifs": repli_motifs,
        },
        "latence_classification_s": {
            "mediane": round(statistics.median(latences), 3) if latences else 0.0,
            "p95": _percentile(latences, 95),
            "max": round(max(latences), 3) if latences else 0.0,
            "budget_production_s": BUDGET_PRODUCTION_S,
            "depassements_budget": sum(1 for t in latences if t > BUDGET_PRODUCTION_S),
        },
        "matrice_confusion": confusion,
        "erreurs_cas_clairs": erreurs_clairs,
    }


def _table_confusion(confusion: dict) -> list[str]:
    """Matrice de confusion en Markdown : lignes = réel, colonnes = prédit."""
    entetes = ["réel \\ prédit", *CATEGORIES]
    lignes = ["| " + " | ".join(entetes) + " |", "|" + "---|" * len(entetes)]
    for reel in CATEGORIES:
        cellules = [str(confusion[reel][predit]) for predit in CATEGORIES]
        lignes.append(f"| **{reel}** | " + " | ".join(cellules) + " |")
    return lignes


def markdown_report(results: dict, meta: dict) -> str:
    clairs = results["justesse_cas_clairs"]
    ambigus = results["justesse_cas_ambigus"]
    repli = results["repli"]
    lat = results["latence_classification_s"]

    # Mise en garde dimensionnée à l'échantillon CLAIR (c'est lui le chiffre de tête).
    n = clairs["total"]
    totaux = [d["total"] for d in results["justesse_par_categorie"].values()]
    min_cat, max_cat = (min(totaux), max(totaux)) if totaux else (0, 0)
    pts_par_erreur = round(100.0 / n, 1) if n else 0.0
    plage_cat = f"{min_cat}" if min_cat == max_cat else f"{min_cat} à {max_cat}"

    # Configuration de masquage : GLiNER actif (production) ou non (écart documenté).
    gliner_on = meta.get("use_gliner", True)
    masquage_txt = "GLiNER actif (conforme à la production)" if gliner_on \
        else "GLiNER désactivé (`use_gliner=False`) — écart vs production, voir réserve"
    reserve_lines: list[str] = []
    if not gliner_on:
        reserve_lines = [
            "> **Réserve — masquage sans GLiNER.** Cette mesure utilise "
            "`use_gliner=False`, ce qui **diffère de la configuration de production** "
            "(GLiNER actif). Raison : le chargement natif de GLiNER plantait de façon "
            "répétée ce jour (access violation `0xC0000005`). GLiNER n'affine que le "
            "masquage des **noms** ; le signal de catégorie vit dans les mots qui "
            "entourent la donnée, qu'aucune couche de masquage ne touche. Tant que la "
            "comparaison avec `use_gliner=True` n'a pas été refaite (tâche de suivi dans "
            "`eval/README.md`), **ce chiffre se présente avec cette réserve** : si la "
            "justesse ne bouge pas, l'écart est sans conséquence ; si elle bouge, c'est "
            "un résultat en soi.",
            "",
        ]

    lines = [
        "# Classification des signalements — PrivacyGuard, chantier B2",
        "",
        f"- Date : {meta['date']}",
        f"- Jeu de données : `{meta['dataset']}`",
        f"- Gabarit : `{meta['gabarit']}`",
        f"- Modèle : `{results['modele']}` (via la passerelle, un seul appel, reprise=False)",
        f"- Cas évalués : {results['n_classifies']} / {results['n_cas']} "
        f"(masquage préalable ; {len(results['masquage_echecs'])} non masquable(s))",
        f"- Dont **{clairs['total']} cas clairs** et **{ambigus['total']} cas ambigus** "
        "(traités séparément ci-dessous).",
        f"- Masquage préalable : {masquage_txt}.",
        "",
        "> **Portée de la mesure — borne haute.** Les textes sont synthétiques et "
        "rédigés dans un vocabulaire proche du gabarit ; une vraie page web est plus "
        "désordonnée. La justesse ci-dessous est donc une **borne haute** (voir la "
        "datasheet `cases_classification_v2`). Côté échantillon, le chiffre de tête "
        f"porte sur {n} cas clairs ({plage_cat} par catégorie) : une erreur sur cas "
        f"clair déplace la justesse globale d'environ {pts_par_erreur} points, mais "
        "chaque **justesse par catégorie** ne repose encore que sur peu de cas et "
        "reste **indicative**.",
        "",
        *reserve_lines,
        "## Justesse sur cas clairs (chiffre de tête)",
        "",
        f"**{clairs['pct']} %** ({clairs['found']}/{clairs['total']}).",
        "",
        "Référence ADR-0002 : seuil de 90 %.",
        "",
        "### Par catégorie (cas clairs)",
        "",
        "| Catégorie attendue | Justesse |",
        "|---|---|",
    ]
    for cat in CATEGORIES:
        data = results["justesse_par_categorie"].get(cat)
        if data:
            lines.append(f"| {cat} | {data['found']}/{data['total']} — {data['pct']} % |")

    lines += ["", "### Par langue (cas clairs)", "", "| Langue | Justesse |", "|---|---|"]
    for lang, data in results["justesse_par_langue"].items():
        lines.append(f"| {lang} | {data['found']}/{data['total']} — {data['pct']} % |")

    # Cas ambigus — rapportés à part, frontière par frontière.
    lines += [
        "", "## Cas ambigus (frontières entre catégories)", "",
        "Pour un cas ambigu, `expected` est la catégorie **la plus défendable** au "
        "regard des définitions ; l'autre côté de la frontière reste plausible. "
        "« Accord » signifie que le modèle a choisi ce côté défendable — un désaccord "
        "est un **signal de frontière**, pas une erreur de classification.",
        "",
        f"Accord avec l'étiquette défendable : **{ambigus['pct']} %** "
        f"({ambigus['found']}/{ambigus['total']}).",
        "",
        "| Cas | Langue | Frontière | Défendable | Obtenu | Accord |",
        "|---|---|---|---|---|---|",
    ]
    for cas in results["cas_ambigus"]:
        lines.append(
            f"| {cas['id']} | {cas['lang']} | {cas['frontiere']} | {cas['expected']} "
            f"| {cas['obtenu']} | {'oui' if cas['accord'] else 'non'} |"
        )

    lines += [
        "", "## Repli déterministe (sortie non exploitable → `other`, confiance 0)", "",
        f"- Taux de repli : **{repli['pct']} %** ({repli['total']}/{results['n_classifies']}).",
        f"- Motifs : erreur de passerelle = {repli['motifs']['erreur_passerelle']} ; "
        f"catégorie inconnue = {repli['motifs']['categorie_inconnue']}.",
        "",
        "> Les cas en repli sont comptés dans la colonne `other` de la matrice : un "
        "repli n'est pas une décision du modèle mais une sortie écartée.",
        "",
        "## Latence de classification", "",
        f"- Médiane : **{lat['mediane']} s** · 95e centile : **{lat['p95']} s** · max : {lat['max']} s.",
        f"- Mesurée avec un délai de {meta['delai_s']} s (hors réchauffement) pour ne pas "
        f"masquer la justesse ; en production le budget est de {lat['budget_production_s']} s "
        "sans reprise.",
        f"- **{lat['depassements_budget']}** cas dépasseraient ce budget de "
        f"{lat['budget_production_s']} s (ils repliraient sur `other` en production).",
        "- (La latence du masquage préalable n'est pas comptée ici.)",
        "",
        "## Matrice de confusion (tous cas, clairs et ambigus)", "",
        "Lignes = catégorie **réelle** (étiquette attendue ; pour un cas ambigu, le "
        "côté défendable) ; colonnes = catégorie **prédite**. La diagonale est "
        "l'accord ; hors diagonale, qui est confondu — ou arbitré — avec qui.",
        "",
    ]
    lines += _table_confusion(results["matrice_confusion"])

    lines += ["", "## Erreurs sur cas clairs (catégorie obtenue ≠ attendue)", ""]
    if not results["erreurs_cas_clairs"]:
        lines.append("Aucune erreur sur cas clair.")
    else:
        lines.append(f"{len(results['erreurs_cas_clairs'])} erreur(s) :")
        lines.append("")
        lines.append("| Cas | Langue | Attendu | Obtenu | Repli | Motif |")
        lines.append("|---|---|---|---|---|---|")
        for err in results["erreurs_cas_clairs"]:
            raison = (err["raison"] or "").replace("|", "\\|")
            lines.append(
                f"| {err['id']} | {err['lang']} | {err['expected']} | {err['obtenu']} "
                f"| {'oui' if err['repli'] else 'non'} | {raison} |"
            )

    if results["masquage_echecs"]:
        lines += ["", "## Cas non masquables (exclus de la justesse)", "",
                  "Le masquage a laissé une donnée en clair — défaut de masquage, pas du classifieur :"]
        for echec in results["masquage_echecs"]:
            lines.append(f"- {echec['id']} ({echec['lang']}, attendu {echec['expected']})")

    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="n'évaluer que les N premiers cas (essai rapide)")
    parser.add_argument("--modele", default=None,
                        help="modèle Ollama à utiliser (défaut : celui de la passerelle)")
    parser.add_argument("--delai", type=float, default=120.0,
                        help="délai par appel pour la MESURE (généreux : isole la justesse "
                             "de la latence ; défaut 120 s). Le budget de production reste 25 s.")
    parser.add_argument("--dataset", default=str(DATASET_DEFAUT),
                        help="jeu de cas à évaluer (défaut : cases_classification_v2.json)")
    parser.add_argument("--no-gliner", dest="use_gliner", action="store_false", default=True,
                        help="désactiver GLiNER au masquage (contourne son plantage natif ; "
                             "écart vs production, signalé en tête du rapport)")
    parser.add_argument("--out", default=str(ROOT / "eval" / "reports" / "resultats_classification_v2"))
    args = parser.parse_args(argv)

    dataset = Path(args.dataset)
    cases = load_cases(dataset, args.limit)

    # Modèle : si non précisé, on laisse le défaut de la passerelle (ADR-0002).
    from app.llm_gateway import MODELE_DEFAUT
    modele = args.modele or MODELE_DEFAUT

    gliner_txt = "GLiNER actif" if args.use_gliner else "sans GLiNER"
    print(f"Classification de {len(cases)} cas avec `{modele}` "
          f"(masquage préalable, {gliner_txt})…", flush=True)
    results = evaluate(cases, modele, args.delai, args.use_gliner)
    meta = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "delai_s": args.delai,
        "dataset": dataset.name,
        "gabarit": GABARIT.name,
        "use_gliner": args.use_gliner,
    }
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
