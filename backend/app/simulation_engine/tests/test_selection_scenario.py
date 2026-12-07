"""Sélection du scénario (FR-P04), déterministe et sans LLM.

Un type est éligible si les jetons de son gabarit, au niveau demandé, sont présents
dans la persona masquée ET autorisés (FR-P03), et si sa condition est remplie :
- remboursement : service `commerce_en_ligne` ;
- réseau social : service `reseau_social`, `messagerie` ou `partage_photo` ;
- offre d'emploi : employeur ou établissement, ou service `emploi` ou
  `reseau_professionnel` ;
- les autres : aucune condition.
Un service ne compte que si `service_utilise` est autorisé ; un attribut sans jeton
que si son type est autorisé. Tri par score B5 du scénario lié, puis ordre fixe de
FR-P04. Jamais harcelement, reputation ni relations.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from app.contracts_models import (
    AttackerScenarioCode,
    PersonaAttributeKind,
    RiskAssessment,
    RiskScenario,
    ServiceCategory,
)

from .outils import (
    JETONS_PERSONA,
    NIVEAUX,
    PERSONA_VIDE,
    TOUS_AUTORISES,
    TYPES,
    USER,
    charger,
    horloge,
    persona,
)

K = PersonaAttributeKind
S = ServiceCategory
R = RiskScenario
EXEMPLE_RISQUE = (Path(__file__).resolve().parents[4] / "docs" / "contrats" / "exemples"
                  / "risk.v1.R02.json")
SANS_CONDITION = ["colis", "banque_fictive", "support_technique", "fausse_facture", "code_qr"]


def module():
    return charger("app.simulation_engine.selection")


def _jetons_requis(t: str, d: int) -> frozenset[str]:
    return charger("app.simulation_engine.gabarits").charger_gabarits("fr").jetons_requis(t, d)


# --- Constantes ------------------------------------------------------------------------
def test_fixed_order_and_scenario_mapping() -> None:
    m = module()
    assert [t.value for t in m.ORDRE_FIXE] == list(TYPES)
    assert {t.value for t in m.TYPE_VERS_SCENARIO} == set(TYPES)
    assert set(m.TYPE_VERS_SCENARIO.values()) <= {R.usurpation, R.phishing_cible,
                                                  R.fraude_financiere}


# --- Éligibilité ------------------------------------------------------------------------
@pytest.mark.parametrize("niveau", NIVEAUX)
def test_rich_persona_all_allowed_gets_every_type(niveau: int) -> None:
    m = module()
    assert [t.value for t in m.selectionner(persona(), TOUS_AUTORISES, niveau)] == list(TYPES)


def test_empty_persona_level_one_gets_unconditional_types_only() -> None:
    m = module()
    choix = m.selectionner(persona(**PERSONA_VIDE), TOUS_AUTORISES, 1)
    assert [t.value for t in choix] == SANS_CONDITION


@pytest.mark.parametrize("niveau", NIVEAUX)
def test_selected_types_only_use_present_and_allowed_tokens(niveau: int) -> None:
    m = module()
    rng = random.Random(20261208)
    for _ in range(40):
        jetons = tuple(j for j in ("<USER_PERSON>", "<USER_EMAIL>", "<USER_PHONE>",
                                   "<USER_HANDLE>") if rng.random() < 0.5)
        autorises = {k for k in K if rng.random() < 0.5}
        p = persona(jetons=jetons)
        utilisables = {j for j in jetons if m.TYPE_DU_JETON[j] in autorises}
        for t in m.selectionner(p, autorises, niveau):
            assert _jetons_requis(t.value, niveau) <= utilisables, (t, niveau)


def test_present_but_not_allowed_token_excludes_the_type() -> None:
    m = module()
    sans_nom = TOUS_AUTORISES - {K.nom}
    for d in NIVEAUX:
        for t in m.selectionner(persona(), sans_nom, d):
            assert "<USER_PERSON>" not in _jetons_requis(t.value, d)


def test_allowed_but_absent_token_excludes_the_type() -> None:
    m = module()
    p = persona(jetons=("<USER_EMAIL>",))
    for d in NIVEAUX:
        for t in m.selectionner(p, TOUS_AUTORISES, d):
            assert _jetons_requis(t.value, d) <= {"<USER_EMAIL>"}


@pytest.mark.parametrize("services, sans_jeton, autorises, attendus", [
    ((S.commerce_en_ligne,), (), TOUS_AUTORISES, {"remboursement"}),
    ((S.commerce_en_ligne,), (), TOUS_AUTORISES - {K.service_utilise}, set()),
    ((S.partage_photo,), (), TOUS_AUTORISES, {"reseau_social"}),
    ((S.messagerie,), (), TOUS_AUTORISES, {"reseau_social"}),
    ((S.emploi,), (), TOUS_AUTORISES, {"offre_emploi"}),
    ((S.reseau_professionnel,), (), TOUS_AUTORISES, {"offre_emploi"}),
    ((), (K.employeur,), TOUS_AUTORISES, {"offre_emploi"}),
    ((), (K.etablissement,), TOUS_AUTORISES, {"offre_emploi"}),
    ((), (K.employeur,), TOUS_AUTORISES - {K.employeur}, set()),
    ((S.streaming, S.blog), (K.ville,), TOUS_AUTORISES, set()),
])
def test_conditions(services, sans_jeton, autorises, attendus: set[str]) -> None:
    m = module()
    p = persona(jetons=(), services=services, sans_jeton=sans_jeton)
    choix = {t.value for t in m.selectionner(p, autorises, 1)}
    assert choix - set(SANS_CONDITION) == attendus


# --- Tri ------------------------------------------------------------------------------------
def test_sorted_by_b5_score_then_fixed_order() -> None:
    m = module()
    scores = {R.usurpation: 50, R.phishing_cible: 20, R.fraude_financiere: 80,
              R.harcelement: 0, R.reputation: 0}
    choix = [t.value for t in m.selectionner(persona(), TOUS_AUTORISES, 3, scores=scores)]
    lie = {t.value: s for t, s in m.TYPE_VERS_SCENARIO.items()}
    rangs = [-scores[lie[t]] for t in choix]
    assert rangs == sorted(rangs)
    for s in {lie[t] for t in choix}:                     # à score égal : ordre FR-P04
        groupe = [t for t in choix if lie[t] == s]
        assert groupe == [t for t in TYPES if t in groupe]


def test_scores_read_from_a_b5_assessment() -> None:
    m = module()
    evaluation = RiskAssessment.model_validate_json(EXEMPLE_RISQUE.read_text(encoding="utf-8"))
    scores = m.scores_depuis_evaluation(evaluation)
    assert set(scores) == set(R)
    assert all(scores[s.scenario] == s.score for s in evaluation.scenarios)


# --- Exclusions ------------------------------------------------------------------------------
def test_harassment_reputation_and_relations_never_matter() -> None:
    m = module()
    base = {R.usurpation: 40, R.phishing_cible: 40, R.fraude_financiere: 40,
            R.harcelement: 0, R.reputation: 0}
    pousse = base | {R.harcelement: 99, R.reputation: 99}
    p1 = persona()
    p2 = persona(relations={"PERSON": 9, "EMAIL": 4},
                 scenarios=(AttackerScenarioCode.harcelement,))
    for d in NIVEAUX:
        ref = m.selectionner(p1, TOUS_AUTORISES, d, scores=base)
        assert m.selectionner(p1, TOUS_AUTORISES, d, scores=pousse) == ref
        assert m.selectionner(p2, TOUS_AUTORISES, d, scores=base) == ref


def test_selected_scenarios_never_carry_a_special_category() -> None:
    from app.persona.categories_particulieres import detecter_texte

    m = module()
    moteur = charger("app.simulation_engine.moteur")
    for d in NIVEAUX:
        for lang in ("fr", "en"):
            for t in m.selectionner(persona(), TOUS_AUTORISES, d):
                msg = moteur.generer_depuis_gabarit(
                    USER, t, d, lang, simulation_id="sim-s61",
                    jetons_autorises=JETONS_PERSONA, horloge=horloge)
                for texte in (msg.subject, msg.body, msg.sender_display):
                    assert detecter_texte(texte) is None, (t, d, lang)


# --- Déterminisme et entrées -------------------------------------------------------------------
def test_deterministic_and_independent_of_input_order() -> None:
    m = module()
    autorises = [K.nom, K.email, K.service_utilise, K.employeur]
    a = m.selectionner(persona(), autorises, 4)
    assert a == m.selectionner(persona(), list(reversed(autorises)), 4)
    assert a == m.selectionner(persona(), set(autorises), 4)


@pytest.mark.parametrize("niveau", [0, 6, -1])
def test_invalid_level_refused(niveau: int) -> None:
    with pytest.raises(ValueError):
        module().selectionner(persona(), TOUS_AUTORISES, niveau)


def test_only_a_masked_persona_is_accepted() -> None:
    m = module()
    brut = json.loads(json.dumps(persona().en_dict()))
    with pytest.raises(TypeError):
        m.selectionner(brut, TOUS_AUTORISES, 1)
