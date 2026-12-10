"""Débit vers le fournisseur externe (ADR-0014) : limite 429 et rythme maximal.

- `attente_429` : attente avant une nouvelle tentative après un HTTP 429. L'en-tête
  `Retry-After` (en secondes) s'il est valide, sinon une attente croissante (2 s, 4 s,
  8 s) ; chaque attente est plafonnée à `ATTENTE_MAX_S`.
- `Rythme` : intervalle minimal entre deux appels externes (`LLM_API_MAX_RPM`), partagé
  dans le processus et sûr entre fils : chaque appel réserve son créneau sous verrou,
  puis attend hors verrou.

L'attente (`dormir`) et l'horloge sont injectables : les tests ne dorment jamais.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable

REPRISES_429 = 3          # nouvelles tentatives au plus après un 429, par appel
ATTENTE_MAX_S = 30.0      # plafond de chaque attente
ATTENTE_BASE_S = 2.0      # attente croissante : 2 s, 4 s, 8 s…

Dormir = Callable[[float], None]


def attente_429(retry_after: str | None, tentative: int) -> float:
    """Attente avant la `tentative`-ième nouvelle tentative (1, 2, 3…), plafonnée.

    Seule la forme en secondes de `Retry-After` est lue ; une date HTTP ou une valeur
    invalide donne l'attente croissante.
    """
    try:
        valeur = float((retry_after or "").strip())
    except ValueError:
        valeur = math.nan
    if not math.isfinite(valeur) or valeur < 0:
        valeur = ATTENTE_BASE_S * 2 ** (tentative - 1)
    return min(valeur, ATTENTE_MAX_S)


class Rythme:
    """Intervalle minimal entre deux appels, partagé par tous les fils du processus."""

    def __init__(self, horloge: Callable[[], float] = time.monotonic) -> None:
        self._horloge = horloge
        self._verrou = threading.Lock()
        self._prochain: float | None = None

    def attendre(self, max_rpm: float | None, dormir: Dormir) -> float:
        """Attend le créneau du prochain appel ; renvoie l'attente (0 sans limite)."""
        if not max_rpm:
            return 0.0
        intervalle = 60.0 / max_rpm
        with self._verrou:
            maintenant = self._horloge()
            depart = maintenant if self._prochain is None else max(maintenant, self._prochain)
            self._prochain = depart + intervalle
        attente = depart - maintenant
        if attente > 0:
            dormir(attente)
        return attente
