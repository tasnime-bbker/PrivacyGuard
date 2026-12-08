"""Routes de l'espace d'analyse (`/api/analyse/...`).

Les erreurs suivent la forme de A : `{"error": {"code", "message"}}`. Elles sont rendues
en `JSONResponse` (et non levées) : le gestionnaire de A transforme tout 409 levé en
`CHECK_STOPPED`, ce qui ferait perdre le code.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.contracts_models import FindingStatus, RiskAssessment
from app.er import DecisionEr, ReponseUtilisateur

from .chaine import ResultatAnalyse, appliquer_journal
from .cles import CleManquante, Cles, charger_cles
from .decisions import JournalAnalyse
from .etat import Analyse, EtatAnalyse, RegistreAnalyses
from .masquage import masquage_disponible as _masquage_disponible
from .profil import identifiants_session
from .recalcul import (
    changer_statut,
    evaluer,
    fiche_courante,
    historique,
    recalculer,
    types_courants,
)
from .travailleur import entree_travailleur
from .vues import vue_etat, vue_fiche, vue_risque, vue_trouvaille

router = APIRouter()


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
    """Services réels, construits au premier appel (remplacés dans les tests)."""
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

MESSAGES = {
    "SESSION_ABSENTE": "Session de collecte introuvable.",
    "ANALYSE_NON_LANCEE": "L'analyse de cette session n'a pas encore été lancée.",
    "ANALYSE_EN_COURS": "L'analyse est en cours.",
    "ANALYSE_ECHOUEE": "L'analyse a échoué ; relancez-la.",
    "COLLECTE_EN_COURS": "La collecte n'est pas terminée.",
    "MASQUAGE_INDISPONIBLE": "Le masquage n'est pas installé : aucune analyse n'est possible.",
    "TROUVAILLE_INCONNUE": "Trouvaille introuvable.",
    "AUCUNE_CONFIRMATION": "Confirmez au moins une trouvaille pour construire la fiche.",
    "ACTION_INCONNUE": "Action introuvable.",
}
STATUTS = {"SESSION_ABSENTE": 404, "TROUVAILLE_INCONNUE": 404, "ACTION_INCONNUE": 404,
           "MASQUAGE_INDISPONIBLE": 503, "CLES_MANQUANTES": 503}


def _erreur(code: str, message: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=STATUTS.get(code, 409),
                        content={"error": {"code": code, "message": message or MESSAGES[code]}})


def _cles(services: ServicesAnalyse) -> Cles | JSONResponse:
    try:
        return services.cles()
    except CleManquante as manque:
        return _erreur("CLES_MANQUANTES",
                       f"Variable {manque.variable} absente ou invalide : voir .env.example.")


def _session(services: ServicesAnalyse, session_id: str):
    """(session, analyse). L'analyse d'une session effacée par A est effacée ici."""
    analyse = services.registre.lire(session_id, session_existe=services.sessions.existe)
    session = services.sessions.session(session_id)
    return session, (analyse if session is not None else None)


def _analyse_terminee(services: ServicesAnalyse, session_id: str) -> Analyse | JSONResponse:
    session, analyse = _session(services, session_id)
    if session is None:
        return _erreur("SESSION_ABSENTE")
    if analyse is None:
        return _erreur("ANALYSE_NON_LANCEE")
    if analyse.etat is EtatAnalyse.en_cours:
        return _erreur("ANALYSE_EN_COURS")
    if analyse.etat is EtatAnalyse.echouee:
        return _erreur("ANALYSE_ECHOUEE")
    return analyse


# --- Lancement et état ------------------------------------------------------------------
@router.post("/api/analyse/{session_id}", status_code=202)
def lancer(session_id: str, services: Services):
    session, analyse = _session(services, session_id)
    if session is None:
        return _erreur("SESSION_ABSENTE")
    if analyse is not None and analyse.etat is EtatAnalyse.en_cours:
        return _erreur("ANALYSE_EN_COURS")
    if services.sessions.collecte_en_cours(session):
        return _erreur("COLLECTE_EN_COURS")
    if not services.masquage_disponible():
        return _erreur("MASQUAGE_INDISPONIBLE")
    cles = _cles(services)
    if isinstance(cles, JSONResponse):
        return cles

    user_id = services.sessions.proprietaire(session)
    maintenant = services.horloge()
    identifiants = identifiants_session(session.get("identity") or {},
                                        session.get("selected_candidates") or [],
                                        user_id=user_id, verifie_le=maintenant)
    instantane = services.sessions.instantane(session_id, session)
    analyse = services.registre.creer(session_id, user_id=user_id)
    analyse.identifiants = identifiants
    entree = entree_travailleur(user_id=user_id, instantane=instantane,
                                identifiants=identifiants, date_ingestion=maintenant)

    def fin(resultat: ResultatAnalyse | None, erreur: str | None) -> None:
        if erreur is not None or resultat is None:
            analyse.echouer(erreur or "ANALYSE_ECHOUEE")
            return
        trouvailles = appliquer_journal(resultat.trouvailles, services.journal, user_id=user_id)
        try:
            with analyse.verrou:
                analyse.trouvailles = list(trouvailles)
                recalculer(analyse, cles=cles, horloge=services.horloge)
                analyse.terminer(trouvailles, resultat.bilan)
        except Exception:  # noqa: BLE001 - aucun détail ne sort
            analyse.echouer("RECALCUL_ECHOUE")

    services.lanceur.lancer(entree, progression=analyse.avancer, fin=fin)
    return vue_etat(analyse)


@router.get("/api/analyse/{session_id}/etat")
def etat(session_id: str, services: Services):
    session, analyse = _session(services, session_id)
    if session is None:
        return _erreur("SESSION_ABSENTE")
    return vue_etat(analyse)


# --- Trouvailles ------------------------------------------------------------------------
class CorpsDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["moi", "pas_moi"]


@router.get("/api/analyse/{session_id}/trouvailles")
def trouvailles(session_id: str, services: Services):
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    with analyse.verrou:
        return {"trouvailles": [vue_trouvaille(t) for t in analyse.trouvailles]}


@router.put("/api/analyse/{session_id}/trouvailles/{finding_id}/decision")
def decider(session_id: str, finding_id: str, corps: CorpsDecision,
            services: Services):
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    cles = _cles(services)
    if isinstance(cles, JSONResponse):
        return cles
    moi = corps.decision == "moi"
    with analyse.verrou:
        if not changer_statut(analyse, finding_id,
                              FindingStatus.confirmed if moi else FindingStatus.rejected):
            return _erreur("TROUVAILLE_INCONNUE")
        cible = next(t for t in analyse.trouvailles if t.finding.id == finding_id)
        services.journal.enregistrer(ReponseUtilisateur(
            user_id=analyse.user_id, content_hash=cible.finding.capture_hash,
            decision=DecisionEr.confirme if moi else DecisionEr.rejete,
            horodatage=services.horloge()))
        recalculer(analyse, cles=cles, horloge=services.horloge)
        return vue_trouvaille(cible)


# --- Fiche ------------------------------------------------------------------------------
@router.get("/api/analyse/{session_id}/fiche")
def fiche(session_id: str, services: Services):
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    with analyse.verrou:
        courante = fiche_courante(analyse)
    if courante is None:
        return _erreur("AUCUNE_CONFIRMATION")
    return vue_fiche(courante)


# --- Risque et mesures ------------------------------------------------------------------
class CorpsSimulation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rangs: list[int] = Field(min_length=1, max_length=50)


def _evaluation_courante(analyse: Analyse, services: ServicesAnalyse) -> RiskAssessment:
    points = historique(analyse)
    if points:
        return points[-1]
    return evaluer(analyse, list(analyse.actions_faites), horloge=services.horloge,
                   types_persona=types_courants(analyse))


def _actions(evaluation: RiskAssessment, rangs: list[int]):
    par_rang = {a.rank: a for a in evaluation.actions}
    if any(r not in par_rang for r in rangs):
        return None
    return [par_rang[r] for r in dict.fromkeys(rangs)]


@router.get("/api/analyse/{session_id}/risque")
def risque(session_id: str, services: Services):
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    with analyse.verrou:
        return vue_risque(_evaluation_courante(analyse, services), historique(analyse),
                          list(analyse.actions_faites))


@router.post("/api/analyse/{session_id}/risque/simuler")
def simuler(session_id: str, corps: CorpsSimulation,
            services: Services):
    """Score si les actions choisies étaient faites. Rien n'est enregistré."""
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    with analyse.verrou:
        choisies = _actions(_evaluation_courante(analyse, services), corps.rangs)
        if choisies is None:
            return _erreur("ACTION_INCONNUE")
        simulee = evaluer(analyse, [*analyse.actions_faites, *choisies],
                          horloge=services.horloge, types_persona=types_courants(analyse))
        return simulee.model_dump(mode="json")


@router.post("/api/analyse/{session_id}/actions/{rang}/fait")
def action_faite(session_id: str, rang: int,
                 services: Services):
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    cles = _cles(services)
    if isinstance(cles, JSONResponse):
        return cles
    with analyse.verrou:
        choisies = _actions(_evaluation_courante(analyse, services), [rang])
        if choisies is None:
            return _erreur("ACTION_INCONNUE")
        analyse.actions_faites.extend(choisies)
        evaluation = recalculer(analyse, cles=cles, horloge=services.horloge)
        return vue_risque(evaluation, historique(analyse), list(analyse.actions_faites))
