#!/usr/bin/env python3
"""
Benchmark des LLM locaux pour Sillage AI - semaine 1 (decision du modele / ADR).

Mesure, pour chaque modele Ollama :
  - la latence (mediane et p95)
  - le taux de JSON valide du premier coup (adherence au format)
  - le taux de JSON conforme au schema attendu
  - l'exactitude de la categorie, globale et par langue

Aucune dependance externe : bibliotheque standard uniquement.

Usage :
    python bench_models.py
    python bench_models.py --models qwen2.5:3b qwen2.5:7b llama3.1:8b
    python bench_models.py --force-json      # compare avec le mode JSON impose d'Ollama
    python bench_models.py --repeat 3        # 3 passages par cas (latence plus fiable)
"""

import argparse
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CATEGORIES = ["contact", "identity", "photo", "old_account", "leaked_password", "other"]
SEVERITIES = ["low", "medium", "high", "critical"]

SYSTEM_PROMPT = (
    "Tu es un classifieur de donnees personnelles exposees en ligne. "
    "On te donne un extrait de page web. Tu reponds UNIQUEMENT par un objet JSON, "
    "sans texte avant ni apres, sans bloc de code markdown.\n"
    "Schema exact attendu :\n"
    '{"category": "<une valeur parmi ' + " | ".join(CATEGORIES) + '>, '
    '"severity": "<une valeur parmi ' + " | ".join(SEVERITIES) + '>, '
    '"reason": "<une phrase courte>"}'
)

USER_TEMPLATE = "Extrait de page web a classer :\n---\n{text}\n---"

JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": CATEGORIES},
        "severity": {"type": "string", "enum": SEVERITIES},
        "reason": {"type": "string"},
    },
    "required": ["category", "severity", "reason"],
}

FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def ollama_chat(host, model, system, user, timeout, fmt=None):
    """Un appel a /api/chat. Renvoie (contenu, secondes, infos, erreur)."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "options": {"temperature": 0, "seed": 42},
    }
    if fmt is not None:
        payload["format"] = fmt

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/api/chat", data=data, headers={"Content-Type": "application/json"}
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        return None, time.perf_counter() - started, {}, f"HTTP {exc.code} : {detail}"
    except urllib.error.URLError as exc:
        return None, time.perf_counter() - started, {}, f"connexion impossible : {exc.reason}"
    except TimeoutError:
        return None, time.perf_counter() - started, {}, "delai depasse"

    elapsed = time.perf_counter() - started
    content = (body.get("message") or {}).get("content", "")
    info = {}
    if body.get("eval_count") and body.get("eval_duration"):
        info["tokens_per_s"] = body["eval_count"] / (body["eval_duration"] / 1e9)
    return content, elapsed, info, None


def analyse(content, expected_category):
    """Verifie le JSON et le schema. Renvoie un dictionnaire de drapeaux."""
    out = {
        "json_strict": False,
        "json_recovered": False,
        "schema_ok": False,
        "category": None,
        "severity": None,
        "category_ok": False,
    }
    if not content:
        return out

    parsed = None
    try:
        parsed = json.loads(content)
        out["json_strict"] = True
    except (json.JSONDecodeError, TypeError):
        candidate = None
        fence = FENCE_RE.search(content)
        if fence:
            candidate = fence.group(1)
        else:
            start, end = content.find("{"), content.rfind("}")
            if 0 <= start < end:
                candidate = content[start : end + 1]
        if candidate:
            try:
                parsed = json.loads(candidate)
                out["json_recovered"] = True
            except json.JSONDecodeError:
                parsed = None

    if not isinstance(parsed, dict):
        return out

    category = parsed.get("category")
    severity = parsed.get("severity")
    out["category"] = category
    out["severity"] = severity
    out["schema_ok"] = (
        category in CATEGORIES
        and severity in SEVERITIES
        and isinstance(parsed.get("reason"), str)
        and parsed.get("reason").strip() != ""
    )
    out["category_ok"] = category == expected_category
    return out


def pct(numerator, denominator):
    return 100.0 * numerator / denominator if denominator else 0.0


def percentile(values, q):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(int(round(q * (len(ordered) - 1))), len(ordered) - 1)
    return ordered[index]


def run_model(host, model, cases, timeout, repeat, fmt):
    print(f"\n=== {model} ===", flush=True)

    warm, _, _, err = ollama_chat(
        host, model, SYSTEM_PROMPT, USER_TEMPLATE.format(text="test"), timeout, fmt
    )
    if err:
        print(f"  !! modele indisponible ({err})", flush=True)
        return None
    del warm

    rows = []
    for case in cases:
        for run_index in range(repeat):
            content, elapsed, info, err = ollama_chat(
                host, model, SYSTEM_PROMPT,
                USER_TEMPLATE.format(text=case["text"]), timeout, fmt,
            )
            flags = analyse(content, case["expected_category"])
            rows.append({
                "case_id": case["id"], "lang": case["lang"], "run": run_index,
                "seconds": round(elapsed, 3), "error": err,
                "expected": case["expected_category"],
                "raw": (content or "")[:400],
                "tokens_per_s": round(info.get("tokens_per_s", 0.0), 1),
                **flags,
            })
            mark = "." if flags["schema_ok"] else ("~" if flags["json_recovered"] else "x")
            print(mark, end="", flush=True)
    print(flush=True)
    return rows


def summarise(rows):
    ok = [r for r in rows if not r["error"]]
    times = [r["seconds"] for r in ok]
    total = len(rows)
    return {
        "n": total,
        "erreurs": sum(1 for r in rows if r["error"]),
        "latence_mediane_s": round(statistics.median(times), 2) if times else 0.0,
        "latence_p95_s": round(percentile(times, 0.95), 2),
        "json_strict_pct": round(pct(sum(r["json_strict"] for r in rows), total), 1),
        "json_apres_nettoyage_pct": round(
            pct(sum(r["json_strict"] or r["json_recovered"] for r in rows), total), 1
        ),
        "schema_ok_pct": round(pct(sum(r["schema_ok"] for r in rows), total), 1),
        "categorie_exacte_pct": round(pct(sum(r["category_ok"] for r in rows), total), 1),
    }


def summarise_by_lang(rows):
    out = {}
    for lang in sorted({r["lang"] for r in rows}):
        subset = [r for r in rows if r["lang"] == lang]
        out[lang] = {
            "n": len(subset),
            "schema_ok_pct": round(pct(sum(r["schema_ok"] for r in subset), len(subset)), 1),
            "categorie_exacte_pct": round(pct(sum(r["category_ok"] for r in subset), len(subset)), 1),
            "latence_mediane_s": round(
                statistics.median([r["seconds"] for r in subset]), 2
            ) if subset else 0.0,
        }
    return out


def markdown_report(results, meta):
    lines = [
        "# Benchmark des modeles locaux - Sillage AI",
        "",
        f"- Date : {meta['date']}",
        f"- Machine : {meta['machine']}",
        f"- Cas de test : {meta['n_cases']} | passages par cas : {meta['repeat']}",
        f"- Mode JSON impose (format) : {'oui' if meta['force_json'] else 'non'}",
        "",
        "## Vue d'ensemble",
        "",
        "| Modele | Latence med. | p95 | JSON du 1er coup | JSON apres nettoyage | Schema OK | Categorie exacte |",
        "|---|---|---|---|---|---|---|",
    ]
    for model, data in results.items():
        s = data["global"]
        lines.append(
            f"| `{model}` | {s['latence_mediane_s']} s | {s['latence_p95_s']} s | "
            f"{s['json_strict_pct']} % | {s['json_apres_nettoyage_pct']} % | "
            f"{s['schema_ok_pct']} % | {s['categorie_exacte_pct']} % |"
        )

    lines += ["", "## Par langue", "",
              "| Modele | Langue | Schema OK | Categorie exacte | Latence med. |",
              "|---|---|---|---|---|"]
    for model, data in results.items():
        for lang, s in data["par_langue"].items():
            lines.append(
                f"| `{model}` | {lang} | {s['schema_ok_pct']} % | "
                f"{s['categorie_exacte_pct']} % | {s['latence_mediane_s']} s |"
            )

    lines += ["", "## Echecs a regarder de pres", ""]
    any_failure = False
    for model, data in results.items():
        for row in data["rows"]:
            if not row["schema_ok"]:
                any_failure = True
                reason = row["error"] or "sortie non conforme"
                lines.append(f"- `{model}` / {row['case_id']} ({row['lang']}) : {reason}")
                if row["raw"]:
                    extract = row["raw"].replace("\n", " ")[:160]
                    lines.append(f"  - sortie brute : `{extract}`")
    if not any_failure:
        lines.append("Aucun echec.")

    lines += ["", "## Decision (a completer a la main)", "",
              "Modele retenu : ", "", "Pourquoi : ", "",
              "Limites acceptees et consequences pour le projet : ", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+",
                        default=["qwen2.5:3b", "qwen2.5:7b", "llama3.1:8b"])
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--cases", default=str(Path(__file__).with_name("cases.json")))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--force-json", action="store_true",
                        help="impose le mode JSON d'Ollama (mesure alors le plancher, pas l'adherence naturelle)")
    parser.add_argument("--machine", default="a completer (RAM, CPU, GPU)")
    parser.add_argument("--out", default="resultats")
    args = parser.parse_args()

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    fmt = JSON_SCHEMA if args.force_json else None

    print(f"{len(cases)} cas x {args.repeat} passage(s) x {len(args.models)} modele(s)")
    print("Legende : . schema OK   ~ JSON recupere apres nettoyage   x echec")

    results = {}
    for model in args.models:
        rows = run_model(args.host, model, cases, args.timeout, args.repeat, fmt)
        if rows is None:
            continue
        results[model] = {
            "global": summarise(rows),
            "par_langue": summarise_by_lang(rows),
            "rows": rows,
        }

    if not results:
        print("\nAucun modele n'a repondu. Ollama est-il lance ? (ollama list)")
        return 1

    meta = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "machine": args.machine,
        "n_cases": len(cases),
        "repeat": args.repeat,
        "force_json": args.force_json,
    }

    Path(f"{args.out}.json").write_text(
        json.dumps({"meta": meta, "resultats": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report = markdown_report(results, meta)
    Path(f"{args.out}.md").write_text(report, encoding="utf-8")

    print("\n" + report.split("## Echecs")[0])
    print(f"Rapport complet : {args.out}.md  |  donnees brutes : {args.out}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
