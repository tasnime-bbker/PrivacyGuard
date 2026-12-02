#!/usr/bin/env python3
"""Garde-fou CI : échoue si un fichier de fixtures contient une donnée personnelle RÉELLE.

Propriétaire : Membre A (avec B).

Règle : `fixtures/` ne doit contenir que des données SYNTHÉTIQUES. Ce script échoue
(code de sortie 1) si un fichier texte contient :
  - un e-mail dont le domaine n'est PAS un domaine d'exemple/réservé ;
  - un numéro de téléphone d'allure réelle (FR 10 chiffres ou format international +…),
    hors motifs manifestement factices (chiffres identiques, p. ex. 00 00 00 00 00).

Usage : python infra/ci/check_fixtures_pii.py [dossier]   (défaut : fixtures)

NB ÉQUIPE : l'ensemble des domaines autorisés et l'heuristique téléphone sont volontairement
conservateurs ; ajustez ALLOWED_EMAIL_DOMAINS / les motifs si de faux positifs apparaissent.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Domaines d'exemple/réservés tolérés (RFC 2606/6761 + domaine projet).
ALLOWED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "example.edu",
    "privacyguard.example",
    "localhost",
}
# Suffixes de domaine réservés tolérés.
ALLOWED_EMAIL_SUFFIXES = (".example", ".invalid", ".test", ".localhost")

# Extensions texte inspectées.
TEXT_SUFFIXES = {
    ".txt", ".md", ".json", ".eml", ".html", ".htm",
    ".csv", ".tsv", ".yaml", ".yml", ".xml", ".ndjson",
}

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
# FR : 0X XX XX XX XX (séparateurs espace/point/tiret optionnels).
PHONE_FR_RE = re.compile(r"\b0[1-9](?:[\s.\-]?\d{2}){4}\b")
# International E.164 : +<cc><national>, 8 à 15 chiffres au total.
PHONE_INTL_RE = re.compile(r"\+\d(?:[\s.\-]?\d){7,14}\b")


def _email_allowed(domain: str) -> bool:
    d = domain.lower()
    if d in ALLOWED_EMAIL_DOMAINS:
        return True
    return any(d.endswith(suffix) for suffix in ALLOWED_EMAIL_SUFFIXES)


def _phone_is_placeholder(match: str) -> bool:
    """Vrai si le numéro est manifestement factice (un seul chiffre répété)."""
    digits = re.sub(r"\D", "", match)
    return len(set(digits)) <= 1


def scan_file(path: Path) -> list[str]:
    violations: list[str] = []
    try:
        text = path.read_text(encoding="utf-8", errors="strict")
    except (UnicodeDecodeError, OSError):
        return violations  # binaire ou illisible : ignoré

    for m in EMAIL_RE.finditer(text):
        domain = m.group(1)
        if not _email_allowed(domain):
            violations.append(f"e-mail potentiellement réel : {m.group(0)}")

    for regex in (PHONE_FR_RE, PHONE_INTL_RE):
        for m in regex.finditer(text):
            if not _phone_is_placeholder(m.group(0)):
                violations.append(f"téléphone potentiellement réel : {m.group(0).strip()}")

    return violations


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path("fixtures")
    if not root.exists():
        print(f"[fixtures-pii] dossier absent : {root} — rien à scanner.")
        return 0

    total = 0
    failures = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        total += 1
        for v in scan_file(path):
            failures += 1
            print(f"::error file={path}::{v}")

    if failures:
        print(f"[fixtures-pii] ÉCHEC : {failures} occurrence(s) suspecte(s) dans {total} fichier(s).")
        return 1

    print(f"[fixtures-pii] OK : {total} fichier(s) inspecté(s), aucune donnée réelle détectée.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
