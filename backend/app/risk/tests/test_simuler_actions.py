"""Plusieurs actions appliquées à la suite (actions « faites » du plan d'action)."""

from __future__ import annotations

import pytest

from app.contracts_models import CaptureMode, FindingCategory
from app.risk import EntreeRisque, evaluer_risque, simuler_action, simuler_actions

from .donnees_exposition import USER, horloge, trouvaille

_C = FindingCategory
_M = CaptureMode


def _entrees() -> list[EntreeRisque]:
    return [
        EntreeRisque(trouvaille("f1", _C.leaked_password, _M.breach_api, 0.95)),
        EntreeRisque(trouvaille("f2", _C.contact, _M.public_page, 0.9)),
        EntreeRisque(trouvaille("f3", _C.old_account, _M.public_page, 0.9)),
    ]


def _evaluation():
    return evaluer_risque(USER, _entrees(), types_persona=None, horloge=horloge)


def test_aucune_action_donne_l_evaluation_de_depart() -> None:
    assert simuler_actions(USER, _entrees(), [], types_persona=None,
                           horloge=horloge) == _evaluation()


def test_une_action_equivaut_a_simuler_action() -> None:
    action = _evaluation().actions[0]
    seule = simuler_action(USER, _entrees(), action, types_persona=None, horloge=horloge)
    assert simuler_actions(USER, _entrees(), [action], types_persona=None,
                           horloge=horloge) == seule


def test_plusieurs_actions_baissent_le_score_sans_jamais_le_monter() -> None:
    depart = _evaluation()
    une = simuler_actions(USER, _entrees(), depart.actions[:1], types_persona=None,
                          horloge=horloge)
    toutes = simuler_actions(USER, _entrees(), depart.actions, types_persona=None,
                             horloge=horloge)
    assert toutes.global_score <= une.global_score <= depart.global_score
    assert toutes.global_score < depart.global_score


def test_action_sur_une_trouvaille_deja_retiree_est_ignoree() -> None:
    depart = _evaluation()
    par_trouvaille = [a for a in depart.actions if a.finding_ids == ["f1"]]
    assert len(par_trouvaille) >= 1
    deux_fois = simuler_actions(USER, _entrees(), par_trouvaille + par_trouvaille,
                                types_persona=None, horloge=horloge)
    une_fois = simuler_actions(USER, _entrees(), par_trouvaille, types_persona=None,
                               horloge=horloge)
    assert deux_fois == une_fois


def test_action_sur_une_trouvaille_inconnue_refusee() -> None:
    action = _evaluation().actions[0].model_copy(update={"finding_ids": ["inconnue"]})
    with pytest.raises(ValueError):
        simuler_actions(USER, _entrees(), [action], types_persona=None, horloge=horloge)
