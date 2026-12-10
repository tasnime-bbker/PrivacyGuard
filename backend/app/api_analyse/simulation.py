"""Routes d'entraînement : message de simulation, résultat et débrief, historique.

Aucun message n'est envoyé d'ici : B produit le message (jetons seulement, jamais une
valeur) et l'affiche en APERÇU dans l'application. L'envoi, le remplacement des jetons
(`assembler`) et la page du lien relèvent de C.

Accès :
- authentification désactivée (local) : aperçu permis ;
- authentification active : âge vérifié (A) ET consentement (C) exigés. Tant que C n'a
  pas branché son consentement (`consentement`), la réponse est 403
  `CONSENTEMENT_ABSENT`.

Le niveau commence à 1 et suit `niveau_suivant`. Il ne baisse jamais en silence : si
aucun scénario n'est possible au niveau courant, la réponse est 409 `AUCUN_SCENARIO`.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.contracts_models import (
    ClueCode,
    ClueField,
    DebriefOutcome,
    PersonaAttributeKind,
    SimulationMessage,
    SimulationScenarioType,
)
from app.persona import PersonaMasquee, vue_masquee
from app.simulation_engine import (
    construire_debrief,
    generer_message,
    niveau_suivant,
    scores_depuis_evaluation,
    selectionner,
)

from .dependances import Services, ServicesAnalyse, analyse_terminee, session_et_analyse
from .erreurs import erreur, session_absente
from .recalcul import fiche_courante, historique

router = APIRouter()

NIVEAU_DEPART = 1
MESSAGES_GARDES = 20   # messages sans réponse gardés par session (les plus anciens partent)
PERSONA_VIDE = PersonaMasquee(jetons=(), attributs_sans_jeton=(), centres_interet=(),
                              services=(), relations={}, scenarios=())


# --- État en mémoire, rattaché à la session de A -------------------------------------------
@dataclass(frozen=True)
class Resultat:
    simulation_id: str
    type: SimulationScenarioType
    niveau: int
    issue: DebriefOutcome
    date: datetime


@dataclass
class EtatSimulation:
    niveau: int = NIVEAU_DEPART
    messages: dict[str, SimulationMessage] = field(default_factory=dict)
    resultats: list[Resultat] = field(default_factory=list)
    verrou: threading.RLock = field(default_factory=threading.RLock, repr=False)


class RegistreSimulations:
    """État par session ; effacé dès que la session de A a disparu."""

    def __init__(self) -> None:
        self._etats: dict[str, EtatSimulation] = {}
        self._verrou = threading.Lock()

    def etat(self, session_id: str, *, session_existe: Callable[[str], bool]
             ) -> EtatSimulation | None:
        with self._verrou:
            if not session_existe(session_id):
                self._etats.pop(session_id, None)
                return None
            return self._etats.setdefault(session_id, EtatSimulation())


# --- Services ----------------------------------------------------------------------------
def _sans_consentement(_user_id: str) -> bool:
    """Le consentement de C n'est pas encore branché : jamais donné."""
    return False


@dataclass
class ServicesSimulation:
    registre: RegistreSimulations
    auth_active: Callable[[], bool]
    compte: Callable[[], Any]                # compte connecté (A), ou None
    consentement: Callable[[str], bool]     # fourni par C
    interroger: Callable[..., Any]          # passerelle du modèle
    horloge: Callable[[], datetime]
    nouvel_id: Callable[[], str]


_services: ServicesSimulation | None = None
_verrou_services = threading.Lock()


def obtenir_services_simulation() -> ServicesSimulation:
    global _services
    with _verrou_services:
        if _services is None:
            from app.llm_gateway import avec_fournisseur_externe, interroger_modele_valide
            from app.services.auth import auth_enabled, principal

            _services = ServicesSimulation(
                registre=RegistreSimulations(), auth_active=auth_enabled, compte=principal.get,
                consentement=_sans_consentement, interroger=avec_fournisseur_externe(interroger_modele_valide),
                horloge=lambda: datetime.now(UTC),
                nouvel_id=lambda: f"sim-{uuid.uuid4().hex[:16]}")
        return _services


ServicesSim = Annotated[ServicesSimulation, Depends(obtenir_services_simulation)]


def _refus(services: ServicesSimulation) -> tuple[str, str] | None:
    """(code, message) du refus d'accès, ou None si l'accès est permis."""
    if not services.auth_active():
        return None
    compte = services.compte()
    if compte is None or not getattr(compte, "age_verified", False):
        return "AGE_NON_VERIFIE", "L'entraînement demande un âge vérifié."
    if not services.consentement(compte.id):
        return "CONSENTEMENT_ABSENT", "L'entraînement demande votre consentement."
    return None


def _contexte(analyse_services: ServicesAnalyse, services: ServicesSimulation,
              session_id: str):
    session, analyse = session_et_analyse(analyse_services, session_id)
    etat = services.registre.etat(session_id,
                                  session_existe=analyse_services.sessions.existe)
    if session is None or etat is None:
        return None
    return session, analyse, etat


# --- Corps -------------------------------------------------------------------------------
class CorpsMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lang: Literal["fr", "en"] = "fr"
    autorises: list[PersonaAttributeKind] = Field(default_factory=list, max_length=20)


class CaseCochee(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: ClueCode
    champ: ClueField
    debut: int = Field(ge=0)


class CorpsResultat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue: DebriefOutcome
    indices: list[CaseCochee] | None = Field(default=None, max_length=50)


# --- Routes ------------------------------------------------------------------------------
@router.post("/api/simulation/{session_id}/message")
def message(session_id: str, corps: CorpsMessage, services_analyse: Services,
            services: ServicesSim):
    trouve = _contexte(services_analyse, services, session_id)
    if trouve is None:
        return session_absente()
    session, analyse, etat = trouve
    refus = _refus(services)
    if refus is not None:
        return erreur(403, *refus)

    persona, scores = PERSONA_VIDE, None
    terminee = analyse_terminee(analyse)
    if terminee is not None:
        with terminee.verrou:
            fiche = fiche_courante(terminee)
            points = historique(terminee)
        if fiche is not None:
            persona = vue_masquee(fiche)
        if points:
            scores = scores_depuis_evaluation(points[-1])

    with etat.verrou:
        niveau = etat.niveau
        types = selectionner(persona, corps.autorises, niveau, scores=scores)
        if not types:
            return erreur(409, "AUCUN_SCENARIO",
                          "Aucun scénario possible à ce niveau : autorisez plus d'attributs.")
        precedent = etat.resultats[-1].type if etat.resultats else None
        choisi = next((t for t in types if t != precedent), types[0])
        simulation_id = services.nouvel_id()
        genere = generer_message(
            services_analyse.sessions.proprietaire(session), choisi.value, niveau,
            corps.lang, simulation_id=simulation_id, persona=persona,
            autorises=corps.autorises, interroger=services.interroger,
            horloge=services.horloge)
        etat.messages[simulation_id] = genere
        while len(etat.messages) > MESSAGES_GARDES:
            del etat.messages[next(iter(etat.messages))]
    return {"mode": "apercu", "niveau": niveau, "message": genere.model_dump(mode="json")}


@router.post("/api/simulation/{session_id}/{simulation_id}/resultat")
def resultat(session_id: str, simulation_id: str, corps: CorpsResultat,
             services_analyse: Services, services: ServicesSim):
    trouve = _contexte(services_analyse, services, session_id)
    if trouve is None:
        return session_absente()
    _session, _analyse, etat = trouve
    with etat.verrou:
        if any(r.simulation_id == simulation_id for r in etat.resultats):
            return erreur(409, "DEJA_REPONDU", "Cette simulation a déjà une réponse.")
        envoye = etat.messages.get(simulation_id)
        if envoye is None:
            return erreur(404, "SIMULATION_INCONNUE", "Simulation introuvable.")
        coches = (None if corps.indices is None
                  else [(c.code, c.champ, c.debut) for c in corps.indices])
        try:
            debrief = construire_debrief(envoye, corps.issue, coches)
        except ValueError:
            return erreur(422, "INDICES_INVALIDES",
                          "Une case cochée ne correspond à aucun indice du message.")
        del etat.messages[simulation_id]
        etat.resultats.append(Resultat(simulation_id=simulation_id,
                                       type=envoye.scenario_type, niveau=envoye.difficulty,
                                       issue=corps.issue, date=services.horloge()))
        etat.niveau = niveau_suivant([r.issue for r in etat.resultats], etat.niveau)
        return {"debrief": debrief.model_dump(mode="json"), "niveau": etat.niveau}


@router.get("/api/simulation/{session_id}/historique")
def historique_simulation(session_id: str, services_analyse: Services,
                          services: ServicesSim):
    trouve = _contexte(services_analyse, services, session_id)
    if trouve is None:
        return session_absente()
    etat = trouve[2]
    refus = _refus(services)
    with etat.verrou:
        return {
            "mode": "apercu",
            "niveau": etat.niveau,
            "acces": {"autorise": refus is None, "code": refus[0] if refus else None},
            "resultats": [{"simulation_id": r.simulation_id, "type": r.type.value,
                           "niveau": r.niveau, "issue": r.issue.value,
                           "date": r.date.isoformat()} for r in etat.resultats],
        }


__all__ = ["RegistreSimulations", "ServicesSimulation", "obtenir_services_simulation",
           "router"]
