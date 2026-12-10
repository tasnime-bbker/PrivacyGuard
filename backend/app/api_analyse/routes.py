"""Routes de l'espace d'analyse : `/api/analyse/...`, plus les routeurs de
l'entraînement (`simulation`), de la vérification de message (`fraude`) et des mesures
(`evaluations`). `main.py` n'a qu'un routeur à inclure : `router`.

Les erreurs suivent la forme de A (voir `erreurs.py`).
"""

from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.contracts_models import FindingStatus, RiskAssessment
from app.er import DecisionEr, ReponseUtilisateur

from . import evaluations, fraude, simulation
from .chaine import ResultatAnalyse, appliquer_journal
from .dependances import (
    Services,
    ServicesAnalyse,
    cles_ou_erreur,
    obtenir_services,
    session_et_analyse,
)
from .erreurs import erreur
from .etat import Analyse, EtatAnalyse
from .origines import relations_visibles, textes_d_origine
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

__all__ = ["ServicesAnalyse", "obtenir_services", "router"]

router = APIRouter()
router.include_router(simulation.router)
router.include_router(fraude.router)
router.include_router(evaluations.router)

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


def _erreur(code: str) -> JSONResponse:
    return erreur(STATUTS.get(code, 409), code, MESSAGES[code])


_cles = cles_ou_erreur
_session = session_et_analyse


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
            # Relevés ici, dans l'instantané analysé : la route ne relit jamais la collecte.
            origines_texte = textes_d_origine(instantane, trouvailles, user_id=user_id)
            relations = relations_visibles(instantane, trouvailles, identifiants,
                                           sel=secrets.token_bytes(16))
        except Exception:  # noqa: BLE001 - l'affichage en clair est facultatif
            origines_texte, relations = {}, []
        try:
            with analyse.verrou:
                analyse.trouvailles = list(trouvailles)
                analyse.origines = origines_texte
                analyse.relations = relations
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


# --- Texte d'origine (affichage seulement) ----------------------------------------------
@router.get("/api/analyse/{session_id}/origines")
def origines(session_id: str, services: Services):
    """Texte d'origine des trouvailles, pour l'affichage au propriétaire de la session.

    Rien n'est journalisé ni envoyé au modèle ; la réponse n'est pas mise en cache. Les
    textes viennent de l'instantané analysé, relevés à la fin de l'analyse (`origines.py`) :
    la collecte de A n'est jamais relue ici.
    """
    analyse = _analyse_terminee(services, session_id)
    if isinstance(analyse, JSONResponse):
        return analyse
    session = services.sessions.session(session_id) or {}
    with analyse.verrou:
        rendues = {}
        for t in analyse.trouvailles:
            origine = analyse.origines.get(t.finding.id)
            if origine is not None:
                rendues[t.finding.id] = {**origine, "identifiants": list(t.identifiants)}
        identifiants = [{"type": i.kind.value, "valeur": i.value}
                        for i in analyse.identifiants]
        relations = list(analyse.relations)
    comptes = [{"plateforme": c.get("platform"), "url": c.get("profile"),
                "nom": c.get("display_name")}
               for c in session.get("selected_candidates") or [] if isinstance(c, dict)]
    return JSONResponse({"origines": rendues, "identifiants": identifiants,
                         "comptes": comptes, "relations": relations},
                        headers={"Cache-Control": "no-store"})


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
