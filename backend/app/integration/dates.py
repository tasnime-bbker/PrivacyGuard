"""Normalisation de la date de publication des sorties amont.

Trois formes réelles rencontrées dans le pipeline de la collègue :
  - chaîne naïve ``"2025-06-03 12:18:18"`` (posts Facebook) ;
  - chaîne ISO-8601 avec ``Z`` (commentaires LinkedIn) ;
  - objet imbriqué ``{"timestamp": epoch_ms, "date": ISO}`` (posts LinkedIn).

Règle absolue : renvoyer ``None`` quand la date manque ou est illisible — **jamais**
une date inventée. Une chaîne naïve (sans fuseau) est supposée **UTC** : c'est une
hypothèse documentée, pas une date fabriquée.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

_EPOCH_CHAINE = re.compile(r"^\d{10,13}$")
# Formats naïfs tolérés (du plus précis au moins précis).
_FORMATS_NAIFS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")


def normaliser_date(valeur: object) -> datetime | None:
    """Convertit une des formes amont en ``datetime`` conscient du fuseau (UTC), ou ``None``.

    N'invente jamais : toute valeur absente, vide ou non interprétable donne ``None``.
    """
    if valeur is None:
        return None
    if isinstance(valeur, bool):  # un booléen n'est pas une date (bool est un int en Python)
        return None
    if isinstance(valeur, (int, float)):
        return _depuis_epoch(valeur)
    if isinstance(valeur, dict):
        # Forme imbriquée : le timestamp prime (plus précis), la chaîne ISO en repli.
        depuis_ts = _depuis_epoch(valeur.get("timestamp"))
        if depuis_ts is not None:
            return depuis_ts
        return _depuis_chaine(valeur.get("date"))
    if isinstance(valeur, str):
        return _depuis_chaine(valeur)
    return None


def _depuis_epoch(valeur: object) -> datetime | None:
    """Epoch en secondes ou millisecondes (> 1e12 = millisecondes) → UTC."""
    if valeur is None or isinstance(valeur, bool):
        return None
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return None
    if nombre <= 0:
        return None
    secondes = nombre / 1000.0 if nombre > 1e12 else nombre
    try:
        return datetime.fromtimestamp(secondes, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _depuis_chaine(valeur: object) -> datetime | None:
    if not isinstance(valeur, str):
        return None
    texte = valeur.strip()
    if not texte:
        return None
    if _EPOCH_CHAINE.fullmatch(texte):
        return _depuis_epoch(int(texte))
    # ISO-8601 (y compris le séparateur espace que gère fromisoformat en 3.11) ;
    # 'Z' n'est pas accepté par fromisoformat avant 3.11 pour tous les cas → on le remplace.
    iso = texte[:-1] + "+00:00" if texte.endswith("Z") else texte
    try:
        parse = datetime.fromisoformat(iso)
    except ValueError:
        parse = None
    if parse is not None:
        # Naïf (sans fuseau) → supposé UTC (hypothèse documentée) ; sinon converti en UTC.
        return parse.replace(tzinfo=UTC) if parse.tzinfo is None else parse.astimezone(UTC)
    for fmt in _FORMATS_NAIFS:
        try:
            return datetime.strptime(texte, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None
