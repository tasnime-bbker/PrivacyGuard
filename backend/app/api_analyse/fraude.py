"""Route « Vérifier un message » : `POST /api/fraude/analyse` → `FraudVerdict` (I-14).

Le texte collé est analysé par `app.fraud.analyser_message` : liens remplacés,
masquage, un seul appel au modèle sur le texte masqué, inspection des liens par
`safe_inspect` (A). Sans masquage installé, rien n'est analysé (503).

Avec `session_id`, les identifiants de l'utilisateur sont masqués en jetons `<USER_…>`
et les trouvailles CONFIRMÉES de son analyse servent à indiquer la source probable
(`exposure`). Sans session, l'analyse marche quand même, sans cette indication.

Le texte n'est ni gardé ni journalisé : il vit le temps de la requête.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.contracts_models import FraudVerdict
from app.fraud import AUCUNE_EXPOSITION, ExpositionFixe, MessageSuspect

from .dependances import Services, analyse_terminee, session_et_analyse
from .erreurs import masquage_indisponible, session_absente
from .masquage import masquage_disponible as _masquage_disponible
from .profil import identifiants_session

router = APIRouter()

LONGUEUR_MAX = 20_000   # caractères ; le modèle ne lit de toute façon qu'un extrait borné


@dataclass
class ServicesFraude:
    analyser: Callable[..., FraudVerdict]       # analyser_message(message, exposition=…)
    masquage_disponible: Callable[[], bool]


_services: ServicesFraude | None = None
_verrou_services = threading.Lock()


def obtenir_services_fraude() -> ServicesFraude:
    global _services
    with _verrou_services:
        if _services is None:
            from app.fraud import analyser_message

            _services = ServicesFraude(analyser=analyser_message,
                                       masquage_disponible=_masquage_disponible)
        return _services


ServicesFr = Annotated[ServicesFraude, Depends(obtenir_services_fraude)]


class CorpsFraude(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texte: str = Field(min_length=1, max_length=LONGUEUR_MAX)
    lang: Literal["fr", "en", "ar"] = "fr"
    session_id: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("texte")
    @classmethod
    def _non_vide(cls, valeur: str) -> str:
        if not valeur.strip():
            raise ValueError("texte vide")
        return valeur


@router.post("/api/fraude/analyse")
def analyser(corps: CorpsFraude, services_analyse: Services, services: ServicesFr):
    if not services.masquage_disponible():
        return masquage_indisponible()
    identifiants: list = []
    exposition = AUCUNE_EXPOSITION
    if corps.session_id is not None:
        session, analyse = session_et_analyse(services_analyse, corps.session_id)
        if session is None:
            return session_absente()
        identifiants = identifiants_session(
            session.get("identity") or {}, session.get("selected_candidates") or [],
            user_id=services_analyse.sessions.proprietaire(session),
            verifie_le=services_analyse.horloge())
        terminee = analyse_terminee(analyse)
        if terminee is not None:
            with terminee.verrou:
                exposition = ExpositionFixe(tuple(t.finding for t in terminee.trouvailles))
    verdict = services.analyser(
        MessageSuspect(contenu=corps.texte.encode("utf-8"), kind="text", lang=corps.lang,
                       identifiants=identifiants),
        exposition=exposition)
    return verdict.model_dump(mode="json")


__all__ = ["LONGUEUR_MAX", "ServicesFraude", "obtenir_services_fraude", "router"]
