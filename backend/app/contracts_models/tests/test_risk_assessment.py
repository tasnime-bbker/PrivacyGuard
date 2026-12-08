"""Contrat I-11, partie risque : `RiskAssessment` (B5, FR-S70 à FR-S74).

L'exemple de référence est le cas R02 (une fuite de mot de passe seule) de
`eval/reports/cas_reference_risque_v1.md`, livré pour C dans
`docs/contrats/exemples/risk.v1.R02.json` (Q8). Données fictives.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts_models import (
    CATEGORY_DATA_TYPES,
    LEVEL_THRESHOLDS,
    ContributionErStatus,
    PersonaAttributeKind,
    RiskAssessment,
    RiskDataType,
    RiskLevel,
    RiskScenario,
    risk_level_for,
)

EXEMPLE = Path(__file__).resolve().parents[4] / "docs" / "contrats" / "exemples" / (
    "risk.v1.R02.json")
SCENARIOS = [s.value for s in RiskScenario]


def _exemple() -> dict:
    return json.loads(EXEMPLE.read_text(encoding="utf-8"))


def _valider(donnees: dict) -> RiskAssessment:
    return RiskAssessment.model_validate_json(json.dumps(donnees))


def _refuse(donnees: dict, motif: str | None = None) -> None:
    with pytest.raises(ValidationError, match=motif):
        _valider(donnees)


def _vide() -> dict:
    d = _exemple()
    d.update(status="vide", global_score=0, level="low", contributions=[], actions=[])
    d["scenarios"] = [{"scenario": s, "score": 0, "level": "low"} for s in SCENARIOS]
    return d


# --- Exemple et vocabulaires ---------------------------------------------------------
def test_reference_example_is_valid_and_round_trips() -> None:
    evaluation = _valider(_exemple())
    assert evaluation.global_score == 63 and evaluation.level == RiskLevel.high
    assert RiskAssessment.model_validate_json(evaluation.model_dump_json()) == evaluation


def test_empty_assessment_is_valid() -> None:
    assert _valider(_vide()).global_score == 0


def test_five_scenarios_of_fr_s70() -> None:
    assert SCENARIOS == ["usurpation", "phishing_cible", "harcelement", "reputation",
                         "fraude_financiere"]


def test_data_types_cover_categories_and_persona_kinds() -> None:
    assert len(CATEGORY_DATA_TYPES) == 6
    assert {t.value for t in RiskDataType} - {t.value for t in CATEGORY_DATA_TYPES} == {
        k.value for k in PersonaAttributeKind}


def test_level_thresholds() -> None:
    assert [s for s, _ in LEVEL_THRESHOLDS] == [75, 50, 25, 0]
    attendus = {0: "low", 24: "low", 25: "medium", 49: "medium", 50: "high", 74: "high",
                75: "critical", 99: "critical"}
    assert {s: risk_level_for(s).value for s in attendus} == attendus


def test_no_free_text_field_in_schema() -> None:
    """Toute chaîne est un code fermé, un motif, une date ou un identifiant opaque."""
    schema = RiskAssessment.model_json_schema()
    libres = []

    def parcourir(noeud: object, chemin: str) -> None:
        if isinstance(noeud, dict):
            if noeud.get("type") == "string" and not (
                    {"enum", "pattern", "format", "const"} & set(noeud)):
                libres.append(chemin)
            for cle, valeur in noeud.items():
                parcourir(valeur, f"{chemin}/{cle}")
        elif isinstance(noeud, list):
            for i, valeur in enumerate(noeud):
                parcourir(valeur, f"{chemin}/{i}")

    parcourir(schema, "")
    assert sorted(libres) == sorted([
        "/$defs/RiskAction/properties/finding_ids/items",
        "/$defs/RiskContribution/properties/finding_id",
        "/properties/user_id",
    ])


# --- Scores et niveaux -------------------------------------------------------------
def test_level_must_match_global_score() -> None:
    d = _exemple()
    d["level"] = "critical"
    _refuse(d, "level")


def test_level_must_match_scenario_score() -> None:
    d = _exemple()
    d["scenarios"][1]["level"] = "high"
    _refuse(d, "level")


def test_score_100_is_refused() -> None:
    d = _exemple()
    d["global_score"] = 100
    _refuse(d)


def test_scenario_score_above_global_is_refused() -> None:
    d = _exemple()
    d["scenarios"][2] = {"scenario": "harcelement", "score": 64, "level": "high"}
    _refuse(d, "dépasse")


@pytest.mark.parametrize("ordre", [SCENARIOS[::-1], SCENARIOS[:4]])
def test_scenarios_must_be_the_five_in_order(ordre: list[str]) -> None:
    d = _exemple()
    par_code = {s["scenario"]: s for s in d["scenarios"]}
    d["scenarios"] = [par_code[s] for s in ordre]
    _refuse(d)


# --- Parts (FR-S72) --------------------------------------------------------------
def test_points_must_sum_to_score_within_one() -> None:
    d = _exemple()
    d["contributions"][0]["points"] = 61.9
    _refuse(d, "somme des parts")
    d["contributions"][0]["points"] = 62.1
    _valider(d)


def test_scenario_points_must_sum_to_scenario_score() -> None:
    d = _exemple()
    d["contributions"][0]["per_scenario"][4]["points"] = 48.0
    _refuse(d, "fraude_financiere")


# --- Contribution (FR-S71) ---------------------------------------------------------
def test_risk_must_be_recomputable_from_factors() -> None:
    d = _exemple()
    d["contributions"][0]["per_scenario"][1]["risk"] = 0.4
    _refuse(d, "risk")


def test_dominant_entry_must_be_the_maximum() -> None:
    d = _exemple()
    d["contributions"][0]["scenario"] = "fraude_financiere"
    _refuse(d, "risque maximal")


def test_risk_is_capped_at_0_99() -> None:
    d = _exemple()
    c = d["contributions"][0]
    c.update(visibility=1.0, er_confidence=1.0, risk=1.0)
    c["per_scenario"][0]["risk"] = 1.0
    _refuse(d)


def test_data_type_must_belong_to_the_finding() -> None:
    d = _exemple()
    d["contributions"][0]["data_types"] = ["mot_de_passe"]
    d["contributions"][0]["per_scenario"][3]["data_type"] = "email"
    _refuse(d, "data_types")


@pytest.mark.parametrize("types", [["email"], ["mot_de_passe", "identite"],
                                   ["mot_de_passe", "mot_de_passe"]])
def test_exactly_one_category_type_without_duplicate(types: list[str]) -> None:
    d = _exemple()
    d["contributions"][0]["data_types"] = types
    _refuse(d, "data_types")


@pytest.mark.parametrize("confiance, statut", [(0.49, "confirmed"), (0.9, "rejected"),
                                               (0.9, "removed"), (0.9, "new")])
def test_only_retained_er_status_and_confidence(confiance: float, statut: str) -> None:
    d = _exemple()
    d["contributions"][0].update(er_confidence=confiance, er_status=statut)
    _refuse(d)
    assert {s.value for s in ContributionErStatus} == {"confirmed", "to_review"}


def test_unknown_freshness_must_be_one_and_flagged() -> None:
    d = _exemple()
    d["contributions"][0]["freshness_known"] = False
    _refuse(d, "fraicheur_inconnue")
    d["flags"]["fraicheur_inconnue"] = 1
    _valider(d)
    d["contributions"][0]["freshness"] = 0.8
    _refuse(d, "1,0")


def test_duplicate_finding_is_refused() -> None:
    d = _exemple()
    d["contributions"].append(copy.deepcopy(d["contributions"][0]))
    _refuse(d, "double")


@pytest.mark.parametrize("valeur", ["nour.fictif@exemple.test", "+216 20 000 111"])
def test_cleartext_pii_in_identifiers_is_refused(valeur: str) -> None:
    d = _exemple()
    d["contributions"][0]["finding_id"] = valeur
    d["actions"][0]["finding_ids"] = [valeur]
    _refuse(d, "en clair")
    d = _exemple()
    d["user_id"] = valeur
    _refuse(d, "en clair")


# --- Statut ----------------------------------------------------------------------
def test_empty_status_requires_no_contribution_and_zero() -> None:
    d = _exemple()
    d["status"] = "vide"
    _refuse(d, "vide")
    d = _vide()
    d["status"] = "ok"
    _refuse(d, "vide")


def test_partial_status_goes_with_sans_persona() -> None:
    d = _exemple()
    d["status"] = "partiel"
    _refuse(d, "sans_persona")
    d["flags"]["sans_persona"] = True
    _valider(d)
    d["status"] = "ok"
    _refuse(d, "partiel")


# --- Actions (FR-S74) --------------------------------------------------------------
def _deux_actions(premier: tuple[str, str, float], second: tuple[str, str, float]) -> dict:
    d = _exemple()
    modele = d["actions"][0]
    d["actions"] = []
    for rang, (code, effort, gain) in enumerate([premier, second], start=1):
        action = copy.deepcopy(modele)
        action.update(rank=rang, code=code, effort=effort, gain=gain)
        d["actions"].append(action)
    return d


def test_actions_sorted_by_gain_then_effort() -> None:
    _valider(_deux_actions(("changer_mot_de_passe", "faible", 37.8),
                           ("demander_effacement", "eleve", 10.0)))
    _valider(_deux_actions(("changer_mot_de_passe", "faible", 10.0),
                           ("demander_effacement", "eleve", 10.0)))
    _refuse(_deux_actions(("demander_effacement", "eleve", 10.0),
                          ("changer_mot_de_passe", "faible", 37.8)), "triées")
    _refuse(_deux_actions(("demander_effacement", "eleve", 10.0),
                          ("changer_mot_de_passe", "faible", 10.0)), "triées")


def test_ranks_are_consecutive() -> None:
    d = _exemple()
    d["actions"][0]["rank"] = 2
    _refuse(d, "rangs")


def test_duplicate_action_is_refused() -> None:
    d = _deux_actions(("changer_mot_de_passe", "faible", 37.8),
                      ("changer_mot_de_passe", "faible", 37.8))
    _refuse(d, "double")


def test_action_on_unknown_finding_is_refused() -> None:
    d = _exemple()
    d["actions"][0]["finding_ids"] = ["f9"]
    _refuse(d, "absente")


def test_action_gain_must_be_positive() -> None:
    d = _exemple()
    d["actions"][0]["gain"] = 0.0
    _refuse(d)


# --- Forme ------------------------------------------------------------------------
def test_free_text_field_is_refused() -> None:
    d = _exemple()
    d["explanation"] = "texte libre"
    _refuse(d)


def test_naive_date_is_refused() -> None:
    d = _exemple()
    d["assessed_at"] = "2026-12-07T12:00:00"
    _refuse(d, "naïf")


@pytest.mark.parametrize("version", ["risque-v1", "exposition", "exposition-v1-beta"])
def test_bareme_version_pattern(version: str) -> None:
    d = _exemple()
    d["bareme_version"] = version
    _refuse(d)
