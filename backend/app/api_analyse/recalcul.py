"""Recalcul de la fiche et du risque, sans modèle (rapide, déterministe).

Appelé à la fin de l'analyse, puis après chaque « c'est moi / pas moi » et chaque
action « faite ». Chaque recalcul ajoute un point à l'historique du risque. La fiche
et l'historique ne sont gardés que CHIFFRÉS (`DepotPersona`, `DepotRisque`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from app.contracts_models import FindingStatus, PersonaSheet, RiskAction, RiskAssessment
from app.persona import PersonaRefusee, TrouvailleDatee, construire_persona
from app.persona.stockage import DepotPersona
from app.risk import DepotRisque, EntreeRisque, simuler_actions, types_depuis_persona

from .chaine import avec_statut
from .cles import Cles
from .etat import Analyse

Horloge = Callable[[], datetime]


def changer_statut(analyse: Analyse, finding_id: str, statut: FindingStatus) -> bool:
    """Change le statut d'une trouvaille ; faux si elle est inconnue.

    Une trouvaille `nom_seul` confirmée prend la probabilité 0,85 (`avec_statut`).
    """
    with analyse.verrou:
        for i, t in enumerate(analyse.trouvailles):
            if t.finding.id == finding_id:
                analyse.trouvailles[i] = replace(t, finding=avec_statut(t.finding, statut))
                return True
    return False


def _fiche(analyse: Analyse, cles: Cles, horloge: Horloge) -> PersonaSheet | None:
    confirmees = [t for t in analyse.trouvailles if t.finding.status is FindingStatus.confirmed]
    if not confirmees or not analyse.identifiants:
        return None
    datees = [TrouvailleDatee(finding=t.finding, fetched_at=t.fetched_at,
                              identifiants=tuple(analyse.identifiants[i] for i in t.identifiants))
              for t in confirmees]
    try:
        return construire_persona(analyse.user_id, datees, analyse.identifiants,
                                  cle=cles.cle_persona(analyse.user_id), horloge=horloge)
    except PersonaRefusee:
        return None


def entrees_risque(analyse: Analyse) -> list[EntreeRisque]:
    return [EntreeRisque(finding=t.finding, publiee_le=t.publiee_le) for t in analyse.trouvailles]


def evaluer(analyse: Analyse, actions: list[RiskAction], *, horloge: Horloge,
            types_persona) -> RiskAssessment:
    """Risque après `actions`. Une action qui vise une trouvaille plus retenue (rejetée
    entre-temps par l'utilisateur) est ignorée."""
    entrees = entrees_risque(analyse)
    base = simuler_actions(analyse.user_id, entrees, [], types_persona=types_persona,
                           horloge=horloge)
    retenues = {c.finding_id for c in base.contributions}
    valides = [a for a in actions if set(a.finding_ids) <= retenues]
    if not valides:
        return base
    return simuler_actions(analyse.user_id, entrees, valides, types_persona=types_persona,
                           horloge=horloge)


def recalculer(analyse: Analyse, *, cles: Cles, horloge: Horloge) -> RiskAssessment:
    """Reconstruit la fiche, réévalue le risque (actions faites comprises), l'enregistre."""
    with analyse.verrou:
        user = analyse.user_id
        if analyse.depot_persona is None:
            analyse.depot_persona = DepotPersona(cles.chiffreur)
        if analyse.depot_risque is None:
            analyse.depot_risque = DepotRisque(cles.chiffreur)
        fiche = _fiche(analyse, cles, horloge)
        if fiche is None:
            analyse.depot_persona.effacer(user, user)
        else:
            analyse.depot_persona.enregistrer(user, fiche)
        types = types_depuis_persona(fiche) if fiche is not None else None
        evaluation = evaluer(analyse, list(analyse.actions_faites), horloge=horloge,
                             types_persona=types)
        analyse.depot_risque.enregistrer(user, evaluation)
        return evaluation


def fiche_courante(analyse: Analyse) -> PersonaSheet | None:
    if analyse.depot_persona is None:
        return None
    return analyse.depot_persona.lire(analyse.user_id, analyse.user_id)


def types_courants(analyse: Analyse):
    fiche = fiche_courante(analyse)
    return types_depuis_persona(fiche) if fiche is not None else None


def historique(analyse: Analyse) -> list[RiskAssessment]:
    if analyse.depot_risque is None:
        return []
    return analyse.depot_risque.historique(analyse.user_id, analyse.user_id)
