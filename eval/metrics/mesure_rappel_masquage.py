#!/usr/bin/env python3
"""Mesure du rappel du moteur de masquage (semaine 3, chantier B).

Applique le masquage à chaque `raw_text` des fixtures et compare aux données
plantées dont `a_masquer` vaut true. Les données `a_masquer=false` (LOCATION,
ORG) sont IGNORÉES du calcul de rappel : elles servent à la résolution d'entité.

Publie, pour le moteur complet (trois couches) :
  - le rappel global et par type d'entité ;
  - le rappel par forme (standard, translitteree, arabizi) — vérifie la couche 3 ;
  - le rappel par langue ;
  - le taux de sur-masquage (texte masqué sans donnée plantée a_masquer=true) ;
  - le temps médian de masquage par document, avec et sans GLiNER ;
  - la liste des échecs (extrait, position) pour pouvoir les corriger.

Sortie en Markdown dans eval/reports/ et en JSON pour les données brutes, sur le
modèle de bench_models.py. Aucun accès réseau : modèles chargés depuis le cache.

Usage :
    python eval/metrics/mesure_rappel_masquage.py
    python eval/metrics/mesure_rappel_masquage.py --limit 40      # échantillon rapide
    python eval/metrics/mesure_rappel_masquage.py --seuil-gliner 0.3

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

# Variables natives posées AVANT tout import des bibliothèques lourdes.
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages"))

from contracts_models import VerifiedIdentifier  # noqa: E402
from masking import load_gliner, masked_spans, occurrence_gate  # noqa: E402

FORMS = ("standard", "translitteree", "arabizi")


def load_identities() -> dict[str, list[VerifiedIdentifier]]:
    """Identifiants vérifiés par utilisateur, construits via le contrat strict."""
    base = ROOT / "fixtures" / "identities"
    out: dict[str, list[VerifiedIdentifier]] = {}
    for path in sorted(base.glob("user_*.json")):
        identity = json.loads(path.read_text(encoding="utf-8"))
        out[identity["id"]] = [
            VerifiedIdentifier.model_validate_json(json.dumps(item, ensure_ascii=False))
            for item in identity["verified_identifiers"]
        ]
    return out


def load_captures(limit: int | None) -> list[tuple[dict, dict]]:
    """Liste de (capture, vérité terrain), éventuellement tronquée pour un essai."""
    base = ROOT / "fixtures" / "captures"
    pairs: list[tuple[dict, dict]] = []
    for path in sorted(base.glob("cap_*.json")):
        if path.name.endswith(".truth.json"):
            continue
        truth = base / f"{path.stem}.truth.json"
        pairs.append((
            json.loads(path.read_text(encoding="utf-8")),
            json.loads(truth.read_text(encoding="utf-8")),
        ))
    return pairs[:limit] if limit else pairs


def _covered_positions(spans, length: int) -> list[bool]:
    """Masque booléen des positions couvertes par un empan masqué."""
    covered = [False] * length
    for span in spans:
        for index in range(max(0, span.start), min(length, span.end)):
            covered[index] = True
    return covered


def _is_masked(item: dict, covered: list[bool]) -> bool:
    """Une donnée plantée est rattrapée si TOUTES ses positions sont masquées."""
    return all(covered[index] for index in range(item["start"], item["end"]))


def pct(numerator: int, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 1) if denominator else 0.0


def evaluate(captures, identities, gliner_threshold, *, use_arabizi=True, use_handle=True):
    """Mesure le rappel du moteur complet et le compare au moteur sans GLiNER."""
    by_type = defaultdict(lambda: {"found": 0, "total": 0})
    by_form = defaultdict(lambda: {"found": 0, "total": 0})
    by_lang = defaultdict(lambda: {"found": 0, "total": 0})
    global_found = global_total = 0
    without_found = without_total = 0
    gate_passed = 0
    masked_chars = over_masked_chars = 0
    times_with: list[float] = []
    times_without: list[float] = []
    failures = []

    for capture, truth in captures:
        text = capture["raw_text"]
        lang = capture["lang"]
        identifiers = identities[capture["user_id"]]
        planted_true = [item for item in truth["planted"] if item["a_masquer"]]

        if occurrence_gate(text, identifiers) is not None:
            gate_passed += 1

        started = time.perf_counter()
        spans = masked_spans(text, identifiers, lang=lang, use_gliner=True,
                             use_arabizi=use_arabizi, use_handle=use_handle)
        times_with.append(time.perf_counter() - started)

        started = time.perf_counter()
        spans_without = masked_spans(text, identifiers, lang=lang, use_gliner=False,
                                     use_arabizi=use_arabizi, use_handle=use_handle)
        times_without.append(time.perf_counter() - started)

        covered = _covered_positions(spans, len(text))
        covered_without = _covered_positions(spans_without, len(text))

        # Sur-masquage : positions masquées hors de toute donnée a_masquer=true.
        true_positions = set()
        for item in planted_true:
            true_positions.update(range(item["start"], item["end"]))
        for index, is_masked in enumerate(covered):
            if is_masked:
                masked_chars += 1
                if index not in true_positions:
                    over_masked_chars += 1

        for item in planted_true:
            entity_type, form = item["type"], item["form"]
            by_type[entity_type]["total"] += 1
            by_form[form]["total"] += 1
            by_lang[lang]["total"] += 1
            global_total += 1
            without_total += 1
            if _is_masked(item, covered):
                by_type[entity_type]["found"] += 1
                by_form[form]["found"] += 1
                by_lang[lang]["found"] += 1
                global_found += 1
            else:
                failures.append({
                    "capture_id": capture["id"], "lang": lang, "type": entity_type,
                    "form": form, "value": item["value"],
                    "start": item["start"], "end": item["end"],
                })
            if _is_masked(item, covered_without):
                without_found += 1

    return {
        "n_captures": len(captures),
        "gate_passed": gate_passed,
        "gliner_threshold": gliner_threshold,
        "recall_global": {"found": global_found, "total": global_total,
                          "pct": pct(global_found, global_total)},
        "recall_sans_gliner": {"found": without_found, "total": without_total,
                               "pct": pct(without_found, without_total)},
        "recall_par_type": {k: {**v, "pct": pct(v["found"], v["total"])}
                            for k, v in sorted(by_type.items())},
        "recall_par_forme": {k: {**by_form[k], "pct": pct(by_form[k]["found"],
                             by_form[k]["total"])} for k in FORMS if k in by_form},
        "recall_par_langue": {k: {**v, "pct": pct(v["found"], v["total"])}
                              for k, v in sorted(by_lang.items())},
        "sur_masquage": {
            "masked_chars": masked_chars, "over_masked_chars": over_masked_chars,
            "pct": pct(over_masked_chars, masked_chars),
        },
        "temps_par_document_s": {
            "avec_gliner_median": round(statistics.median(times_with), 3),
            "sans_gliner_median": round(statistics.median(times_without), 3),
            "avec_gliner_total": round(sum(times_with), 1),
        },
        "echecs": failures,
    }


def markdown_report(results, meta) -> str:
    recall = results["recall_global"]
    without = results["recall_sans_gliner"]
    lines = [
        "# Rappel du moteur de masquage — PrivacyGuard, semaine 3",
        "",
        f"- Date : {meta['date']}",
        f"- Captures évaluées : {results['n_captures']} "
        f"(portillon FR-S31 franchi : {results['gate_passed']})",
        f"- Seuil GLiNER : {results['gliner_threshold']}",
        f"- Chargement de GLiNER : {meta['gliner_load_s']} s (mesuré à part)",
        "",
        "## Rappel global",
        "",
        "| Moteur | Données masquées | Rappel |",
        "|---|---|---|",
        f"| Trois couches | {recall['found']}/{recall['total']} | **{recall['pct']} %** |",
        f"| Sans GLiNER (couches 1 + 3) | {without['found']}/{without['total']} "
        f"| {without['pct']} % |",
        "",
        "Objectifs du cahier des charges : ≥ 98 % sur e-mails et téléphones, "
        "≥ 90 % sur les noms de tiers.",
        "",
        "## Rappel par type d'entité",
        "",
        "| Type | Rappel |",
        "|---|---|",
    ]
    for entity_type, data in results["recall_par_type"].items():
        lines.append(f"| {entity_type} | {data['found']}/{data['total']} — {data['pct']} % |")

    lines += ["", "## Rappel par forme (couche 3)", "",
              "| Forme | Rappel |", "|---|---|"]
    for form, data in results["recall_par_forme"].items():
        lines.append(f"| {form} | {data['found']}/{data['total']} — {data['pct']} % |")

    lines += ["", "## Rappel par langue", "", "| Langue | Rappel |", "|---|---|"]
    for lang, data in results["recall_par_langue"].items():
        lines.append(f"| {lang} | {data['found']}/{data['total']} — {data['pct']} % |")

    over = results["sur_masquage"]
    times = results["temps_par_document_s"]
    lines += [
        "", "## Sur-masquage et temps", "",
        f"- Sur-masquage : {over['pct']} % du texte masqué ne correspond à aucune "
        f"donnée a_masquer=true ({over['over_masked_chars']}/{over['masked_chars']} "
        "caractères).",
        f"- Temps médian par document : **{times['avec_gliner_median']} s** avec GLiNER, "
        f"{times['sans_gliner_median']} s sans (couches 1 + 3).",
        f"- Temps total du masquage complet : {times['avec_gliner_total']} s.",
        "", "## Échecs (données a_masquer=true non masquées)", "",
    ]
    if not results["echecs"]:
        lines.append("Aucun échec.")
    else:
        lines.append(f"{len(results['echecs'])} échec(s). Détail :")
        lines.append("")
        lines.append("| Capture | Langue | Type | Forme | Position | Extrait |")
        lines.append("|---|---|---|---|---|---|")
        for failure in results["echecs"]:
            excerpt = failure["value"].replace("|", "\\|")
            lines.append(
                f"| {failure['capture_id']} | {failure['lang']} | {failure['type']} "
                f"| {failure['form']} | {failure['start']}–{failure['end']} | {excerpt} |"
            )
    lines.append("")
    return "\n".join(lines)


def _extract(results) -> dict[str, float]:
    """Chiffres clés d'une configuration, pour le tableau comparatif."""
    return {
        "global": results["recall_global"]["pct"],
        "arabizi": results["recall_par_forme"].get("arabizi", {}).get("pct", 0.0),
        "handle": results["recall_par_type"].get("HANDLE", {}).get("pct", 0.0),
        "person": results["recall_par_type"].get("PERSON", {}).get("pct", 0.0),
        "address": results["recall_par_type"].get("ADDRESS", {}).get("pct", 0.0),
        "over": results["sur_masquage"]["pct"],
    }


def comparison_markdown(rows) -> str:
    """Tableau avant/après des recogniseurs expérimentaux (arabizi, pseudonymes)."""
    lines = [
        "## Avant / après — heuristique arabizi (couche 1) et recogniseur de pseudonymes",
        "",
        "Chaque ligne active un recogniseur de plus, GLiNER inclus. On lit le gain de "
        "rappel face au coût en sur-masquage.",
        "",
        "| Configuration | Rappel arabizi | Rappel HANDLE | Rappel PERSON | "
        "Rappel ADDRESS | Rappel global | Sur-masquage |",
        "|---|---|---|---|---|---|---|",
    ]
    for label, e in rows:
        lines.append(
            f"| {label} | {e['arabizi']} % | {e['handle']} % | {e['person']} % | "
            f"{e['address']} % | {e['global']} % | {e['over']} % |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="n'évaluer que les N premières captures (essai rapide)")
    parser.add_argument("--seuil-gliner", type=float, default=0.4, dest="gliner_threshold",
                        help="seuil de confiance GLiNER (défaut 0.4)")
    parser.add_argument("--compare", action="store_true",
                        help="mesurer en un seul processus l'avant/après arabizi et pseudonymes "
                             "(lourd : quatre passes GLiNER ; préférer --no-arabizi/--no-handle "
                             "en processus séparés si le chargement natif est instable)")
    parser.add_argument("--no-arabizi", action="store_true", dest="no_arabizi",
                        help="désactiver l'heuristique arabizi (couche 1) pour cette passe")
    parser.add_argument("--no-handle", action="store_true", dest="no_handle",
                        help="désactiver le recogniseur de pseudonymes (couche 1) pour cette passe")
    parser.add_argument("--label", default=None,
                        help="étiquette de configuration inscrite dans les métadonnées")
    parser.add_argument("--out", default=str(ROOT / "eval" / "reports" / "resultats_masquage_semaine3"))
    args = parser.parse_args(argv)

    use_arabizi = not args.no_arabizi
    use_handle = not args.no_handle

    captures = load_captures(args.limit)
    identities = load_identities()

    print("Chargement de GLiNER (une seule fois)…", flush=True)
    gliner_load_s = round(load_gliner(), 1)
    print(f"GLiNER chargé en {gliner_load_s} s.", flush=True)
    print(f"Masquage de {len(captures)} capture(s)…", flush=True)

    results = evaluate(captures, identities, args.gliner_threshold,
                       use_arabizi=use_arabizi, use_handle=use_handle)
    meta = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "gliner_load_s": gliner_load_s,
        "use_arabizi": use_arabizi,
        "use_handle": use_handle,
        "label": args.label,
    }
    report = markdown_report(results, meta)

    if args.compare:
        rows = []
        configs = [
            ("base (sans arabizi ni pseudos)", {"use_arabizi": False, "use_handle": False}),
            ("+ heuristique arabizi", {"use_arabizi": True, "use_handle": False}),
            ("+ recogniseur de pseudonymes", {"use_arabizi": False, "use_handle": True}),
        ]
        for label, flags in configs:
            print(f"[compare] {label}…", flush=True)
            rows.append((label, _extract(
                evaluate(captures, identities, args.gliner_threshold, **flags))))
        rows.append(("final (tout activé)", _extract(results)))
        report = report + "\n" + comparison_markdown(rows)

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
