"""Recalcul de la fiche et du risque après une décision ou une action faite."""

from __future__ import annotations

import base64

from app.contracts_models import FindingStatus, RiskStatus
from app.integration import depuis_results_json

from ..chaine import analyser
from ..cles import charger_cles
from ..etat import RegistreAnalyses
from ..profil import profil_entite
from ..recalcul import changer_statut, fiche_courante, historique, recalculer
from .conftest import QUAND, USER, FauxClasseur, faux_masqueur

CLES = charger_cles({"ANALYSE_ENCRYPTION_KEY": base64.urlsafe_b64encode(b"\x01" * 32).decode(),
                     "PERSONA_HMAC_KEY": base64.urlsafe_b64encode(b"\x02" * 32).decode()})


def _horloge():
    return QUAND


def _analyse(instantane, identifiants):
    analyse = RegistreAnalyses().creer("s1", user_id=USER)
    analyse.identifiants = list(identifiants)
    resultat = analyser(depuis_results_json(instantane, user_id=USER, date_ingestion=QUAND),
                        identifiants, profil_entite(identifiants), user_id=USER,
                        masquer=faux_masqueur, classer=FauxClasseur())
    analyse.terminer(resultat.trouvailles, resultat.bilan)
    return analyse


def test_premier_calcul_et_historique(instantane, identifiants) -> None:
    analyse = _analyse(instantane, identifiants)
    evaluation = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert evaluation.user_id == USER
    assert [e.global_score for e in historique(analyse)] == [evaluation.global_score]


def test_sans_confirmation_pas_de_fiche_et_risque_partiel(instantane, identifiants) -> None:
    analyse = _analyse(instantane, identifiants)
    for t in list(analyse.trouvailles):
        changer_statut(analyse, t.finding.id, FindingStatus.to_review)
    evaluation = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert fiche_courante(analyse) is None
    assert evaluation.status in {RiskStatus.partiel, RiskStatus.vide}


def test_confirmer_construit_la_fiche(instantane, identifiants) -> None:
    analyse = _analyse(instantane, identifiants)
    for t in list(analyse.trouvailles):
        changer_statut(analyse, t.finding.id, FindingStatus.confirmed)
    recalculer(analyse, cles=CLES, horloge=_horloge)
    fiche = fiche_courante(analyse)
    assert fiche is not None and fiche.user_id == USER
    assert fiche.attributes


def test_rejeter_retire_la_trouvaille_du_risque(instantane, identifiants) -> None:
    analyse = _analyse(instantane, identifiants)
    avant = recalculer(analyse, cles=CLES, horloge=_horloge)
    for t in list(analyse.trouvailles):
        changer_statut(analyse, t.finding.id, FindingStatus.rejected)
    apres = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert apres.contributions == []
    assert apres.global_score <= avant.global_score
    assert len(historique(analyse)) == 2


def test_action_faite_appliquee_puis_ignoree_si_trouvaille_rejetee(
        instantane, identifiants) -> None:
    analyse = _analyse(instantane, identifiants)
    for t in list(analyse.trouvailles):
        changer_statut(analyse, t.finding.id, FindingStatus.confirmed)
    depart = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert depart.actions
    analyse.actions_faites.append(depart.actions[0])
    apres = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert apres.global_score <= depart.global_score
    for t in list(analyse.trouvailles):
        changer_statut(analyse, t.finding.id, FindingStatus.rejected)
    recalculer(analyse, cles=CLES, horloge=_horloge)  # l'action périmée ne fait pas échouer


def test_rien_n_est_garde_en_clair(instantane, identifiants) -> None:
    analyse = _analyse(instantane, identifiants)
    for t in list(analyse.trouvailles):
        changer_statut(analyse, t.finding.id, FindingStatus.confirmed)
    recalculer(analyse, cles=CLES, horloge=_horloge)
    stockes = str(analyse.depot_persona.chiffres()) + str(analyse.depot_risque.chiffres())
    for ident in identifiants:
        assert ident.value not in stockes
    assert "contact" not in stockes  # chiffré : même les codes ne se lisent pas
