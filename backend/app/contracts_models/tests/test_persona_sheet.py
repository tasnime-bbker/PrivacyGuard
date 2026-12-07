"""Tests du contrat I-11 PersonaSheet (données inventées, aucune valeur réelle)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.contracts_models import (
    UNCLASSIFIED_SOURCE,
    AttackerScenario,
    AttackerScenarioCode,
    CaptureMode,
    GraphEdge,
    GraphEdgeKind,
    GraphNode,
    GraphNodeKind,
    InterestCategory,
    PersonaAttribute,
    PersonaAttributeKind,
    PersonaGraph,
    PersonaSheet,
    RelationCount,
    RelationType,
    ServiceCategory,
)

BUILT_AT = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
SEEN_AT = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
REF = "a" * 64
K = PersonaAttributeKind


def _attr(**over: object) -> PersonaAttribute:
    values: dict[str, object] = {
        "kind": K.email,
        "identifier_ref": REF,
        "finding_ids": ["f-1"],
        "source_domains": ["annuaire.example"],
        "source_modes": [CaptureMode.public_page],
        "observed_at": SEEN_AT,
        "confidence": 0.9,
    }
    values.update(over)
    return PersonaAttribute(**values)


def _graph() -> PersonaGraph:
    return PersonaGraph(
        nodes=[GraphNode(id="u", kind=GraphNodeKind.utilisateur, label="utilisateur"),
               GraphNode(id="a1", kind=GraphNodeKind.attribut, label="email"),
               GraphNode(id="s1", kind=GraphNodeKind.source, label="annuaire.example")],
        edges=[GraphEdge(source="u", target="a1", kind=GraphEdgeKind.expose),
               GraphEdge(source="a1", target="s1", kind=GraphEdgeKind.trouve_sur)],
    )


def _sheet(**over: object) -> PersonaSheet:
    values: dict[str, object] = {
        "user_id": "user-1",
        "built_at": BUILT_AT,
        "rules_version": "persona-v1",
        "attributes": [_attr()],
        "relations": [RelationCount(relation_type=RelationType.PERSON, mentions=2, findings=1)],
        "scenarios": [AttackerScenario(code=AttackerScenarioCode.hameconnage_cible,
                                       attribute_kinds=[K.email, K.employeur],
                                       explanation="phrase figée")],
        "graph": _graph(),
        "excluded_findings": 0,
    }
    values.update(over)
    return PersonaSheet(**values)


def test_valid_sheet_roundtrip() -> None:
    sheet = _sheet()
    assert PersonaSheet.model_validate_json(sheet.model_dump_json()) == sheet


@pytest.mark.parametrize("kind", [K.nom, K.email, K.telephone, K.pseudo, K.ville,
                                  K.employeur, K.etablissement])
def test_identifier_kinds_need_a_ref_only(kind: PersonaAttributeKind) -> None:
    assert _attr(kind=kind).identifier_ref == REF
    with pytest.raises(ValidationError, match="identifier_ref"):
        _attr(kind=kind, identifier_ref=None)
    with pytest.raises(ValidationError):
        _attr(kind=kind, interest=InterestCategory.sport)


def test_interest_and_service_need_their_category_only() -> None:
    interest = _attr(kind=K.centre_interet, identifier_ref=None, interest=InterestCategory.sport)
    service = _attr(kind=K.service_utilise, identifier_ref=None,
                    service=ServiceCategory.reseau_social)
    assert interest.interest is InterestCategory.sport
    assert service.service is ServiceCategory.reseau_social
    with pytest.raises(ValidationError):
        _attr(kind=K.centre_interet, identifier_ref=None)
    with pytest.raises(ValidationError):
        _attr(kind=K.centre_interet, interest=InterestCategory.sport)   # ref en trop
    with pytest.raises(ValidationError):
        _attr(kind=K.service_utilise, identifier_ref=None, interest=InterestCategory.sport)


def test_ref_must_be_hex64() -> None:
    with pytest.raises(ValidationError):
        _attr(identifier_ref="pas-un-hmac")


def test_interest_vocabulary_is_closed() -> None:
    with pytest.raises(ValidationError):
        _attr(kind=K.centre_interet, identifier_ref=None, interest="religion")
    with pytest.raises(ValidationError):
        _attr(kind="sante")


def test_no_free_text_field_on_attribute() -> None:
    with pytest.raises(ValidationError):
        _attr(value="texte libre")


@pytest.mark.parametrize("domain", ["jean.dupont@example.com", "tel-20123456.example"])
def test_cleartext_pii_in_domain_is_refused(domain: str) -> None:
    with pytest.raises(ValidationError, match="clair"):
        _attr(source_domains=[domain])


def test_cleartext_pii_in_graph_label_is_refused() -> None:
    with pytest.raises(ValidationError, match="clair"):
        GraphNode(id="s1", kind=GraphNodeKind.source, label="joindre 20 123 456")


def test_cleartext_pii_in_explanation_is_refused() -> None:
    with pytest.raises(ValidationError, match="clair"):
        AttackerScenario(code=AttackerScenarioCode.harcelement, attribute_kinds=[K.telephone],
                         explanation="appeler le 20 123 456")


def test_evidence_lists_are_required_and_unique() -> None:
    with pytest.raises(ValidationError):
        _attr(finding_ids=[])
    with pytest.raises(ValidationError):
        _attr(finding_ids=["f-1", "f-1"])
    with pytest.raises(ValidationError):
        _attr(source_domains=[])


def test_confidence_bounds() -> None:
    with pytest.raises(ValidationError):
        _attr(confidence=1.2)


def test_naive_or_non_utc_dates_are_refused() -> None:
    with pytest.raises(ValidationError, match="naïf"):
        _attr(observed_at=datetime(2026, 11, 30, 8, 0))
    with pytest.raises(ValidationError, match="naïf"):
        _sheet(built_at=datetime(2026, 12, 7, 10, 0))
    shifted = datetime(2026, 11, 30, 9, 0, tzinfo=timezone(timedelta(hours=1)))
    assert _attr(observed_at=shifted).observed_at == SEEN_AT


def test_graph_edges_must_reference_known_nodes() -> None:
    nodes = [GraphNode(id="u", kind=GraphNodeKind.utilisateur, label="utilisateur")]
    with pytest.raises(ValidationError, match="nœud"):
        PersonaGraph(nodes=nodes, edges=[GraphEdge(source="u", target="x",
                                                   kind=GraphEdgeKind.expose)])
    with pytest.raises(ValidationError, match="unique"):
        PersonaGraph(nodes=nodes * 2, edges=[])


def test_relations_are_counts_and_types_only() -> None:
    with pytest.raises(ValidationError):
        RelationCount(relation_type=RelationType.PERSON, mentions=-1, findings=0)
    with pytest.raises(ValidationError):
        RelationCount(relation_type=RelationType.PERSON, mentions=1, findings=1, name="x")
    assert set(RelationType) == {RelationType(t) for t in
                                 ("PERSON", "EMAIL", "PHONE", "HANDLE", "IBAN", "ADDRESS")}


def test_scenario_needs_at_least_one_attribute_kind() -> None:
    with pytest.raises(ValidationError):
        AttackerScenario(code=AttackerScenarioCode.harcelement, attribute_kinds=[],
                         explanation="phrase figée")


def test_four_scenario_codes() -> None:
    assert {c.value for c in AttackerScenarioCode} == {
        "usurpation_identite", "hameconnage_cible", "reinitialisation_compte", "harcelement"}


def test_sheet_refuses_duplicate_scenarios_and_negative_exclusions() -> None:
    scenario = AttackerScenario(code=AttackerScenarioCode.harcelement,
                                attribute_kinds=[K.telephone], explanation="phrase figée")
    with pytest.raises(ValidationError, match="scénario"):
        _sheet(scenarios=[scenario, scenario])
    with pytest.raises(ValidationError):
        _sheet(excluded_findings=-1)


def test_special_categories_are_absent_from_every_vocabulary() -> None:
    """Allow-list : aucun code d'aucune énumération ne nomme une catégorie particulière."""
    interdits = ("sante", "religion", "politique", "orientation", "origine", "rencontre",
                 "syndic", "judiciaire", "casier", "ethni", "sexe", "sexuel")
    vocabulaires = [PersonaAttributeKind, InterestCategory, ServiceCategory]
    for enum in vocabulaires:
        for code in enum:
            assert not any(mot in code.value for mot in interdits), code


def test_unclassified_source_label_is_accepted() -> None:
    assert UNCLASSIFIED_SOURCE == "site_non_classe"
    assert _attr(source_domains=[UNCLASSIFIED_SOURCE]).source_domains == [UNCLASSIFIED_SOURCE]


@pytest.mark.parametrize("domain", ["annuaire.example/fiche/12", "/chemin", "a b.example", ""])
def test_source_is_never_a_path_or_free_text(domain: str) -> None:
    with pytest.raises(ValidationError):
        _attr(source_domains=[domain])
