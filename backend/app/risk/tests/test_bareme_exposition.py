"""Barème exposition-v1 (B5) : complétude, valeurs du cahier des charges §4.8, gel.

Le test de gel ÉCHOUE si une constante change. Ne pas mettre à jour l'empreinte :
créer une nouvelle version (`exposition-v1.1` ou `exposition-v2`), l'annoncer, et
la mesurer. Les cas de référence (`eval/reports/cas_reference_risque_v1.md`) sont
calculés à la main avec exposition-v1.
"""

from __future__ import annotations

from app.contracts_models import (
    LEVEL_THRESHOLDS,
    AttackerScenarioCode,
    CaptureMode,
    FindingCategory,
    FindingStatus,
    PersonaAttributeKind,
    RiskActionCode,
    RiskDataType,
    RiskEffort,
    RiskScenario,
)
from app.risk.bareme_exposition import (
    ACTIONS,
    ALPHA,
    BAREME_EXPOSITION_V1,
    EXPLOITABILITE,
    FRAICHEUR_ANCIENNE,
    FRAICHEUR_INCONNUE,
    PLAFOND_RISQUE,
    SCENARIO_DEPUIS_PERSONA,
    SENSIBILITE,
    SEUIL_ER,
    STATUTS_RETENUS,
    TRANCHES_FRAICHEUR,
    TYPE_PAR_ATTRIBUT,
    TYPE_PAR_CATEGORIE,
    VISIBILITE_ARCHIVE,
    VISIBILITE_INDEXEE,
    VISIBILITE_PAR_MODE,
    EffetAction,
    empreinte_bareme,
)

EMPREINTE_EXPOSITION_V1 = "891fb14e090fcb2b0ffdbc78cf7782e54570bd61d9554fa126ce0098501da3df"


# --- Gel -----------------------------------------------------------------------
def test_version_is_exposition_v1() -> None:
    assert BAREME_EXPOSITION_V1.version == "exposition-v1"


def test_bareme_v1_is_frozen() -> None:
    assert empreinte_bareme() == EMPREINTE_EXPOSITION_V1, (
        "barème exposition-v1 modifié : créer une nouvelle version, "
        "ne pas changer l'empreinte de exposition-v1")


def test_fingerprint_is_deterministic() -> None:
    assert empreinte_bareme() == empreinte_bareme(BAREME_EXPOSITION_V1)


# --- Complétude ----------------------------------------------------------------
def test_every_category_and_attribute_has_a_type() -> None:
    assert set(TYPE_PAR_CATEGORIE) == set(FindingCategory)
    assert set(TYPE_PAR_ATTRIBUT) == set(PersonaAttributeKind)
    assert set(TYPE_PAR_CATEGORIE.values()) | set(TYPE_PAR_ATTRIBUT.values()) == set(
        RiskDataType)


def test_every_type_has_a_sensitivity_and_a_full_exploitability_row() -> None:
    assert set(SENSIBILITE) == set(RiskDataType)
    assert set(EXPLOITABILITE) == set(RiskDataType)
    for ligne in EXPLOITABILITE.values():
        assert tuple(ligne) == tuple(RiskScenario)


def test_every_capture_mode_has_a_visibility() -> None:
    assert set(VISIBILITE_PAR_MODE) == set(CaptureMode)


def test_every_action_and_persona_scenario_is_mapped() -> None:
    assert set(ACTIONS) == set(RiskActionCode)
    assert set(SCENARIO_DEPUIS_PERSONA) == set(AttackerScenarioCode)
    assert set(SCENARIO_DEPUIS_PERSONA.values()) <= set(RiskScenario)


def test_all_factors_are_in_unit_interval_and_nonzero() -> None:
    valeurs = [*SENSIBILITE.values(), *VISIBILITE_PAR_MODE.values(),
               VISIBILITE_INDEXEE, VISIBILITE_ARCHIVE, FRAICHEUR_ANCIENNE,
               FRAICHEUR_INCONNUE, *(f for _, f in TRANCHES_FRAICHEUR)]
    valeurs += [v for ligne in EXPLOITABILITE.values() for v in ligne.values()]
    assert all(0.0 < v <= 1.0 for v in valeurs)


# --- Valeurs du cahier des charges §4.8 et des décisions Q1 à Q6 ---------------------
def test_sensitivity_follows_spec_and_q6() -> None:
    t = RiskDataType
    assert SENSIBILITE[t.mot_de_passe] == SENSIBILITE[t.identite] == 1.0
    assert SENSIBILITE[t.telephone] == 0.7
    assert SENSIBILITE[t.email] == SENSIBILITE[t.employeur] == SENSIBILITE[t.photo] == 0.4
    assert SENSIBILITE[t.pseudo] == SENSIBILITE[t.ville] == 0.2
    assert SENSIBILITE[t.nom] == 0.2  # Q6
    assert SENSIBILITE[t.centre_interet] == SENSIBILITE[t.service_utilise] == 0.2  # Q6


def test_visibility_follows_spec_and_q5() -> None:
    assert VISIBILITE_PAR_MODE[CaptureMode.search_api] == 1.0
    assert VISIBILITE_PAR_MODE[CaptureMode.public_page] == 0.7
    assert VISIBILITE_PAR_MODE[CaptureMode.export_import] == 0.4
    assert VISIBILITE_PAR_MODE[CaptureMode.oauth] == 0.4
    assert VISIBILITE_PAR_MODE[CaptureMode.breach_api] == 0.7  # Q5
    assert VISIBILITE_INDEXEE == 1.0
    assert VISIBILITE_ARCHIVE == 0.3


def test_freshness_follows_spec_and_q4() -> None:
    assert TRANCHES_FRAICHEUR == ((365, 1.0), (1095, 0.8))
    assert FRAICHEUR_ANCIENNE == 0.6
    assert FRAICHEUR_INCONNUE == 1.0  # Q4 : pire cas, avec indicateur


def test_retention_follows_q3() -> None:
    assert STATUTS_RETENUS == {FindingStatus.confirmed, FindingStatus.to_review}
    assert SEUIL_ER == 0.50


def test_aggregation_constants() -> None:
    assert ALPHA == 1.0
    assert PLAFOND_RISQUE == 0.99
    assert BAREME_EXPOSITION_V1.seuils_niveau == LEVEL_THRESHOLDS


def test_reset_scenario_maps_to_usurpation_q1() -> None:
    assert SCENARIO_DEPUIS_PERSONA[AttackerScenarioCode.reinitialisation_compte] == (
        RiskScenario.usurpation)


def test_action_rules_are_consistent() -> None:
    mdp = ACTIONS[RiskActionCode.changer_mot_de_passe]
    assert (mdp.effet, mdp.type_neutralise, mdp.effort) == (
        EffetAction.neutraliser_type, RiskDataType.mot_de_passe, RiskEffort.faible)
    deref = ACTIONS[RiskActionCode.demander_dereferencement]
    assert (deref.si_visibilite, deref.visibilite_apres) == (1.0, 0.7)
    assert ACTIONS[RiskActionCode.supprimer_compte].effort == RiskEffort.moyen
    eff = ACTIONS[RiskActionCode.demander_effacement]
    assert eff.effort == RiskEffort.eleve
    assert CaptureMode.breach_api not in eff.si_modes  # une base de fuites n'efface pas
    for regle in ACTIONS.values():
        if regle.effet == EffetAction.visibilite:
            assert regle.visibilite_apres is not None and regle.si_visibilite is not None
            assert regle.visibilite_apres < regle.si_visibilite  # une action fait baisser
