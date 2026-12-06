from __future__ import annotations

import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

ARABIC = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"
LATIN = "a b t th j h kh d dh r z s sh s d t z a gh f q k l m n h w y".split()
ARABIZI = "a b t th j 7 5 d dh r z s sh 9 dh t z 3 gh f 9 k l m n h w y".split()
NORMALIZE_ARABIC = str.maketrans("أإآؤئىةـ", "اااوييه ")


def name_variants(name: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", name)
    plain = "".join(letter for letter in decomposed if not unicodedata.combining(letter))
    normalized = " ".join(plain.translate(NORMALIZE_ARABIC).split())
    variants = [name, normalized]
    if any(letter in ARABIC for letter in normalized):
        for alphabet in (LATIN, ARABIZI):
            variants.append(normalized.translate(str.maketrans(dict(zip(ARABIC, alphabet, strict=True)))))
    return list(dict.fromkeys(variants))


@lru_cache(maxsize=1)
def procedures() -> dict:
    return yaml.safe_load(Path(__file__).with_name("deletion_procedures.yaml").read_text(encoding="utf-8"))


def account_inventory(snapshot: dict) -> list[dict]:
    entries = []
    catalogue = procedures()
    status = {run.get("profile"): run["state"] for run in snapshot.get("agent_runs", [])}
    for candidate in snapshot.get("selected_candidates", []):
        platform = candidate["platform"]
        url = candidate["profile"]
        entries.append({"platform": platform, "profile": url, "priority": "review" if status.get(url) in {"complete", "partial"} else "optional",
                        "procedure": catalogue.get(platform, catalogue["Other"])})
    return entries
