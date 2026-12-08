"""Cas de référence du score d'exposition (B5) : les dix cas calculés à la main.

Écrits AVANT le moteur : tant que `app.risk.exposition` n'existe pas, chaque test
échoue sur `charger_moteur` (« moteur absent »), pas à la collecte. Les valeurs
attendues viennent de `eval/reports/cas_reference_risque_v1.md` ; elles ne se
modifient pas pour faire passer le moteur. Un écart se corrige dans le moteur, ou,
si le calcul à la main est faux, dans le document ET ici, avec la raison écrite.
"""

from __future__ import annotations

import importlib
from types import ModuleType

import pytest

from app.contracts_models import RiskAssessment, RiskScenario
from app.risk.tests.donnees_exposition import CAS_REFERENCE, USER, CasReference, horloge

TOL_RISQUE = 1e-9
TOL_CENTIEME = 0.011  # parts et gains arrondis au centième


def charger_moteur() -> ModuleType:
    """Importe le moteur ; tant qu'il n'existe pas, le test ÉCHOUE (et n'erre pas)."""
    try:
        return importlib.import_module("app.risk.exposition")
    except ModuleNotFoundError as exc:
        pytest.fail(f"moteur absent : {exc.name} (Phase 2 de B5)")


def evaluer(moteur: ModuleType, cas: CasReference) -> RiskAssessment:
    entrees = [moteur.EntreeRisque(finding=e.finding, publiee_le=e.publiee_le,
                                   indexee=e.indexee) for e in cas.entrees]
    return moteur.evaluer_risque(USER, entrees, types_persona=cas.types_persona,
                                 horloge=horloge)


_IDS = [cas.id for cas in CAS_REFERENCE]


def test_there_are_ten_reference_cases() -> None:
    assert _IDS == [f"R{i:02d}" for i in range(1, 11)]


@pytest.mark.parametrize("cas", CAS_REFERENCE, ids=_IDS)
def test_reference_case_scores(cas: CasReference) -> None:
    moteur = charger_moteur()
    evaluation = evaluer(moteur, cas)
    assert evaluation.status.value == cas.statut
    assert evaluation.global_score == cas.score
    assert evaluation.level.value == cas.niveau
    assert tuple(s.scenario for s in evaluation.scenarios) == tuple(RiskScenario)
    assert tuple(s.score for s in evaluation.scenarios) == cas.scores_scenarios
    assert evaluation.excluded_findings == cas.exclues
    assert evaluation.flags.fraicheur_inconnue == cas.fraicheur_inconnue
    assert evaluation.flags.sans_persona is (cas.types_persona is None)


@pytest.mark.parametrize("cas", CAS_REFERENCE, ids=_IDS)
def test_reference_case_contributions(cas: CasReference) -> None:
    moteur = charger_moteur()
    evaluation = evaluer(moteur, cas)
    obtenues = {c.finding_id: c for c in evaluation.contributions}
    assert set(obtenues) == set(cas.contributions)
    for fid, attendue in cas.contributions.items():
        c = obtenues[fid]
        risques = tuple(item.risk for item in c.per_scenario)
        assert risques == pytest.approx(attendue.risques, abs=TOL_RISQUE), fid
        assert c.risk == pytest.approx(max(attendue.risques), abs=TOL_RISQUE)
        assert (c.scenario.value, c.data_type.value) == (attendue.scenario, attendue.data_type)
        assert c.points == pytest.approx(attendue.points, abs=TOL_CENTIEME), fid
        assert c.er_status.value == attendue.er_status
        assert c.freshness == attendue.freshness
        assert c.freshness_known is attendue.freshness_known


@pytest.mark.parametrize("cas", CAS_REFERENCE, ids=_IDS)
def test_reference_case_actions(cas: CasReference) -> None:
    moteur = charger_moteur()
    evaluation = evaluer(moteur, cas)
    obtenues = [(a.rank, a.code.value, tuple(a.finding_ids), a.effort.value)
                for a in evaluation.actions]
    attendues = [(rang, a.code, (a.finding_id,), a.effort)
                 for rang, a in enumerate(cas.actions, start=1)]
    assert obtenues == attendues
    for action, attendue in zip(evaluation.actions, cas.actions, strict=True):
        assert action.gain == pytest.approx(attendue.gain, abs=TOL_CENTIEME)
        gains = tuple(g.gain for g in action.gains_by_scenario)
        assert gains == pytest.approx(attendue.gains_par_scenario, abs=TOL_CENTIEME)


@pytest.mark.parametrize("cas", CAS_REFERENCE, ids=_IDS)
def test_reference_case_is_a_valid_contract(cas: CasReference) -> None:
    moteur = charger_moteur()
    evaluation = evaluer(moteur, cas)
    relue = RiskAssessment.model_validate_json(evaluation.model_dump_json())
    assert relue == evaluation
    assert evaluation.user_id == USER
    assert evaluation.assessed_at == horloge()
    assert evaluation.bareme_version == "exposition-v1"
