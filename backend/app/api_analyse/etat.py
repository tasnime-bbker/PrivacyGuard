"""État des analyses, en mémoire, rattaché aux sessions de collecte de A.

Une analyse vit tant que sa session existe. Quand A efface une session, l'analyse
correspondante est effacée à la lecture suivante (`lire`) ou par `purger` : aucun
appel de A n'est nécessaire pour la mémoire.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from .chaine import Bilan, TrouvailleAnalysee


class EtatAnalyse(StrEnum):
    en_cours = "en_cours"
    terminee = "terminee"
    echouee = "echouee"


SessionExiste = Callable[[str], bool]


@dataclass
class Analyse:
    """Analyse d'une session. Les champs de calcul sont remplis par les routes."""

    session_id: str
    user_id: str
    etat: EtatAnalyse = EtatAnalyse.en_cours
    etape: str = "preparation"
    faits: int = 0
    total: int = 0
    erreur: str | None = None
    bilan: Bilan | None = None
    trouvailles: list[TrouvailleAnalysee] = field(default_factory=list)
    identifiants: list[Any] = field(default_factory=list)      # VerifiedIdentifier
    # Textes d'origine des trouvailles (affichage au propriétaire seul), en mémoire.
    origines: dict[str, dict[str, str]] = field(default_factory=dict)
    # Tiers comptés (clés opaques propres à l'analyse), jamais nommés.
    relations: list[dict[str, str]] = field(default_factory=list)
    actions_faites: list[Any] = field(default_factory=list)    # RiskAction
    depot_persona: Any = None                                  # DepotPersona (chiffré)
    depot_risque: Any = None                                   # DepotRisque (chiffré)
    verrou: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def avancer(self, faits: int, total: int) -> None:
        with self.verrou:
            self.faits, self.total = faits, total

    def terminer(self, trouvailles: list[TrouvailleAnalysee], bilan: Bilan) -> None:
        with self.verrou:
            self.trouvailles = list(trouvailles)
            self.bilan = bilan
            self.etat = EtatAnalyse.terminee
            self.etape = "terminee"

    def echouer(self, code: str) -> None:
        with self.verrou:
            self.etat = EtatAnalyse.echouee
            self.erreur = code


class RegistreAnalyses:
    """Analyses par session ; accès concurrents protégés par un verrou."""

    def __init__(self) -> None:
        self._analyses: dict[str, Analyse] = {}
        self._verrou = threading.Lock()

    def creer(self, session_id: str, *, user_id: str) -> Analyse:
        analyse = Analyse(session_id=session_id, user_id=user_id)
        with self._verrou:
            self._analyses[session_id] = analyse
        return analyse

    def lire(self, session_id: str, *, session_existe: SessionExiste) -> Analyse | None:
        if not session_existe(session_id):
            self.effacer(session_id)
            return None
        with self._verrou:
            return self._analyses.get(session_id)

    def effacer(self, session_id: str) -> bool:
        with self._verrou:
            return self._analyses.pop(session_id, None) is not None

    def purger(self, *, session_existe: SessionExiste) -> int:
        with self._verrou:
            mortes = [s for s in self._analyses if not session_existe(s)]
            for session_id in mortes:
                del self._analyses[session_id]
        return len(mortes)
