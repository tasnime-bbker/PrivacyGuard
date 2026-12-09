"""Services partagés par les routes de l'espace d'analyse (remplacés dans les tests)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from fastapi.responses import JSONResponse

from .cles import CleManquante, Cles, charger_cles
from .decisions import JournalAnalyse
from .erreurs import erreur
from .etat import Analyse, EtatAnalyse, RegistreAnalyses
from .masquage import masquage_disponible as _masquage_disponible


@dataclass
class ServicesAnalyse:
    registre: RegistreAnalyses
    sessions: Any            # AccesSessionsA ou un double
    lanceur: Any             # LanceurSousProcessus ou un double
    journal: JournalAnalyse
    cles: Callable[[], Cles]
    horloge: Callable[[], datetime]
    masquage_disponible: Callable[[], bool]


_services: ServicesAnalyse | None = None
_verrou_services = threading.Lock()


def obtenir_services() -> ServicesAnalyse:
    """Services réels, construits au premier appel."""
    global _services
    with _verrou_services:
        if _services is None:
            from app.services.scan_jobs import state_directory

            from .lanceur import LanceurSousProcessus
            from .sessions_a import AccesSessionsA

            _services = ServicesAnalyse(
                registre=RegistreAnalyses(), sessions=AccesSessionsA(),
                lanceur=LanceurSousProcessus(),
                journal=JournalAnalyse(state_directory() / "analyse" / "decisions.jsonl"),
                cles=charger_cles, horloge=lambda: datetime.now(UTC),
                masquage_disponible=_masquage_disponible)
        return _services


Services = Annotated[ServicesAnalyse, Depends(obtenir_services)]


def cles_ou_erreur(services: ServicesAnalyse) -> Cles | JSONResponse:
    try:
        return services.cles()
    except CleManquante as manque:
        return erreur(503, "CLES_MANQUANTES",
                      f"Variable {manque.variable} absente ou invalide : voir .env.example.")


def session_et_analyse(services: ServicesAnalyse, session_id: str):
    """(session, analyse). L'analyse d'une session effacée par A est effacée ici."""
    analyse = services.registre.lire(session_id, session_existe=services.sessions.existe)
    session = services.sessions.session(session_id)
    return session, (analyse if session is not None else None)


def analyse_terminee(analyse: Analyse | None) -> Analyse | None:
    """L'analyse si elle est terminée, sinon None."""
    if analyse is None or analyse.etat is not EtatAnalyse.terminee:
        return None
    return analyse
