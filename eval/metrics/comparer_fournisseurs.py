#!/usr/bin/env python3
"""Comparaison Ollama local / API externe compatible OpenAI (ADR-0014) sur le jeu FICTIF
de classification (`eval/datasets/cases_classification_v2.json`).

Pour chaque fournisseur : même masquage (sans GLiNER), même `classifier_signalement`
(même gabarit, même délai), puis justesse (tous les cas, et cas clairs à part),
taux de repli et latence (médiane, 95e centile).

Garde-fous :
- le script NE S'EXÉCUTE QUE si `LLM_API_KEY`, `LLM_API_BASE_URL` et `LLM_API_MODEL`
  sont passées EXPLICITEMENT dans l'environnement du processus ; il ne lit pas `.env` ;
- le rapport ne contient ni la clé ni l'URL (vérifié avant écriture) ; il cite le nom
  du modèle externe ;
- le texte envoyé est masqué, puis contrôlé par la passerelle (`TEXTE_NON_MASQUE`).

Usage (PowerShell) :
    $env:LLM_API_BASE_URL="https://…/v1"; $env:LLM_API_MODEL="…"; $env:LLM_API_KEY="…"
    python eval/metrics/comparer_fournisseurs.py --limit 10
    python eval/metrics/comparer_fournisseurs.py --sans-local     # Ollama indisponible
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.classification import classifier_signalement  # noqa: E402
from app.contracts_models import MaskedDocument  # noqa: E402
from app.llm_gateway import MODELE_DEFAUT  # noqa: E402

JEU_DEFAUT = ROOT / "eval" / "datasets" / "cases_classification_v2.json"
SORTIE_DEFAUT = ROOT / "eval" / "reports"
VARIABLES = ("LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL")
DELAI_S = 60.0


def variables_manquantes(env=os.environ) -> list[str]:
    return [nom for nom in VARIABLES if not (env.get(nom) or "").strip()]


def masqueur_presidio():
    """Masquage de production sans GLiNER ; identifiants vides (jeu fictif)."""
    from app.masking.masking import mask

    def masquer(texte: str, lang: str) -> str:
        return mask(texte, [], lang=lang if lang in ("fr", "en") else "fr", use_gliner=False)[0]

    return masquer


def _centile(valeurs: list[float], p: float) -> float:
    if not valeurs:
        return 0.0
    ordonnees = sorted(valeurs)
    return ordonnees[min(len(ordonnees) - 1, round(p * (len(ordonnees) - 1)))]


def evaluer(cas: list[dict], masquer, *, externe: bool) -> dict:
    """Classe chaque cas avec le fournisseur demandé ; métriques sans aucun contenu."""
    if externe:
        os.environ["LLM_PROVIDER"] = "openai_compatible"
    else:
        os.environ.pop("LLM_PROVIDER", None)
    justes = clairs = justes_clairs = replis = 0
    latences: list[float] = []
    motifs: Counter[str] = Counter()
    for c in cas:
        document = MaskedDocument(text=masquer(c["text"], c.get("lang", "fr")),
                                  source_capture_id=str(c["id"]), lang=c.get("lang", "fr"))
        depart = time.perf_counter()
        resultat = classifier_signalement(document, delai_s=DELAI_S)
        latences.append(time.perf_counter() - depart)
        juste = resultat.categorie.value == c["expected_category"]
        justes += juste
        if not c.get("ambigu"):
            clairs += 1
            justes_clairs += juste
        if resultat.repli:
            replis += 1
            motifs[(resultat.raison or "").split(" (")[0]] += 1
    n = len(cas)
    return {
        "cas": n,
        "justesse": round(justes / n, 3) if n else 0.0,
        "justesse_cas_clairs": round(justes_clairs / clairs, 3) if clairs else 0.0,
        "cas_clairs": clairs,
        "taux_repli": round(replis / n, 3) if n else 0.0,
        "motifs_repli": dict(motifs),
        "latence_s": {"mediane": round(statistics.median(latences), 3) if latences else 0.0,
                      "p95": round(_centile(latences, 0.95), 3)},
    }


def rapport_markdown(resultats: dict, meta: dict) -> str:
    lignes = [
        "# Comparaison des fournisseurs de modèle — classification (ADR-0014)", "",
        f"- Jeu : `{meta['jeu']}` (fictif), {meta['cas']} cas ; masquage sans GLiNER.",
        f"- Date : {meta['date']}.",
        f"- Local : Ollama `{meta['modele_local']}` · Externe : `{meta['modele_externe']}` "
        "(URL et clé jamais écrites).", "",
        "| Fournisseur | Justesse | Justesse cas clairs | Repli | Latence médiane | 95e centile |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for nom, r in resultats.items():
        lignes.append(f"| {nom} | {r['justesse']:.1%} | {r['justesse_cas_clairs']:.1%} | {r['taux_repli']:.1%} "
                      f"| {r['latence_s']['mediane']} s | {r['latence_s']['p95']} s |")
    lignes += ["", "Motifs de repli : " + "; ".join(
        f"{nom} : {r['motifs_repli'] or 'aucun'}" for nom, r in resultats.items()), "",
        "Le modèle local reste la référence (ADR-0002) ; l'API externe sert à la démo seulement.", ""]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", type=Path, default=JEU_DEFAUT)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--sans-local", action="store_true", help="ne pas mesurer Ollama")
    parser.add_argument("--sortie", type=Path, default=SORTIE_DEFAUT)
    args = parser.parse_args(argv)

    manquantes = variables_manquantes()
    if manquantes:
        print("Refus : passez explicitement dans l'environnement " + ", ".join(manquantes)
              + " (le fichier .env n'est pas lu).", file=sys.stderr)
        return 2
    cle, url = os.environ["LLM_API_KEY"], os.environ["LLM_API_BASE_URL"]

    cas = json.loads(args.dataset.read_text(encoding="utf-8"))[: args.limit]
    masquer = masqueur_presidio()
    resultats: dict[str, dict] = {}
    if not args.sans_local:
        resultats["Ollama local"] = evaluer(cas, masquer, externe=False)
    resultats["API externe"] = evaluer(cas, masquer, externe=True)
    os.environ.pop("LLM_PROVIDER", None)

    meta = {"jeu": args.dataset.name, "cas": len(cas), "date": datetime.now(UTC).date().isoformat(),
            "modele_local": MODELE_DEFAUT, "modele_externe": os.environ["LLM_API_MODEL"]}
    texte_md = rapport_markdown(resultats, meta)
    texte_json = json.dumps({"meta": meta, "resultats": resultats}, ensure_ascii=False, indent=2)
    for texte in (texte_md, texte_json):
        if cle in texte or url in texte:  # garde-fou : jamais de secret dans le rapport
            print("Refus d'écrire : le rapport contiendrait la clé ou l'URL.", file=sys.stderr)
            return 3
    args.sortie.mkdir(parents=True, exist_ok=True)
    (args.sortie / "comparaison_fournisseurs_v1.md").write_text(texte_md, encoding="utf-8")
    (args.sortie / "comparaison_fournisseurs_v1.json").write_text(texte_json, encoding="utf-8")
    print(f"Rapport écrit dans {args.sortie} ({len(cas)} cas).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
