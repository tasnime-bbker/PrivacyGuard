"""FR-S63 (vue attaquant), FR-S65 (graphe) et persona masquée pour B6 (données inventées)."""

from __future__ import annotations

import pytest

from app.contracts_models import (
    UNCLASSIFIED_SOURCE,
    AttackerScenarioCode,
    GraphEdgeKind,
    GraphNodeKind,
    IdentifierKind,
    InterestCategory,
    PersonaAttributeKind,
    PersonaSheet,
    ServiceCategory,
)
from app.llm_gateway.politique import _jetons_valides
from app.persona import PHRASES_SCENARIOS, construire_persona, scenarios_attaquant, vue_masquee
from app.persona.domaines import ClasseDomaine, ClassementDomaines
from app.persona.tests.donnees import CLE, VALEURS, horloge, ident, trouvaille

K = PersonaAttributeKind
S = AttackerScenarioCode
CLASSEMENT = ClassementDomaines({
    "code.example": ClasseDomaine(service=ServiceCategory.depot_code,
                                  interet=InterestCategory.technologie),
})


def _fiche(identifiants, *trouvailles) -> PersonaSheet:
    return construire_persona("user-fictif-1", list(trouvailles), identifiants, cle=CLE,
                              horloge=horloge, classement=CLASSEMENT)


# --- Vue attaquant (FR-S63) : règles déterministes ---------------------------------------


@pytest.mark.parametrize(("types", "attendus"), [
    (set(), set()),
    ({K.email}, set()),
    ({K.nom, K.email, K.ville}, {S.usurpation_identite, S.harcelement}),
    ({K.email, K.employeur}, {S.hameconnage_cible, S.harcelement}),
    ({K.email, K.service_utilise}, {S.hameconnage_cible}),
    ({K.telephone, K.ville, K.etablissement},
     {S.reinitialisation_compte, S.harcelement, S.hameconnage_cible}),
    ({K.pseudo, K.ville, K.centre_interet}, {S.reinitialisation_compte, S.harcelement}),
    ({K.pseudo, K.ville}, {S.harcelement}),
    ({K.nom, K.ville, K.employeur}, set()),   # aucun moyen de contact : aucun scénario
])
def test_scenario_rules(types, attendus) -> None:
    assert {s.code for s in scenarios_attaquant(types)} == attendus


def test_scenarios_list_the_kinds_that_trigger_them() -> None:
    (usurpation,) = (s for s in scenarios_attaquant({K.nom, K.email, K.ville, K.service_utilise})
                     if s.code is S.usurpation_identite)
    assert usurpation.attribute_kinds == [K.nom, K.email, K.ville]


def test_phrases_are_fixed_one_per_scenario() -> None:
    assert set(PHRASES_SCENARIOS) == set(S)
    for scenario in scenarios_attaquant(set(K)):
        assert scenario.explanation == PHRASES_SCENARIOS[scenario.code]


def test_sheet_carries_the_scenarios(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", trouves=identifiants))
    assert {s.code for s in fiche.scenarios} == set(S)


# --- Graphe (FR-S65) -------------------------------------------------------------------


def test_graph_links_user_attributes_sources_and_relations(identifiants) -> None:
    fiche = _fiche(identifiants,
                   trouvaille("f1", extrait="<USER_EMAIL> et <OTHER_PERSON_1>"),
                   trouvaille("f2", domaine="code.example", extrait="<USER_EMAIL>"))
    noeuds = {n.id: n for n in fiche.graph.nodes}
    par_type = {}
    for noeud in fiche.graph.nodes:
        par_type.setdefault(noeud.kind, []).append(noeud)
    assert len(par_type[GraphNodeKind.utilisateur]) == 1
    assert len(par_type[GraphNodeKind.attribut]) == len(fiche.attributes)
    # Règles par défaut (persona-v2) : domaine hors liste d'autorisation -> générique.
    assert {n.label for n in par_type[GraphNodeKind.source]} == {UNCLASSIFIED_SOURCE,
                                                                 "code.example"}
    assert [n.label for n in par_type[GraphNodeKind.relation]] == ["PERSON"]
    aretes = {(noeuds[a.source].kind, noeuds[a.target].kind, a.kind) for a in fiche.graph.edges}
    assert aretes == {
        (GraphNodeKind.utilisateur, GraphNodeKind.attribut, GraphEdgeKind.expose),
        (GraphNodeKind.attribut, GraphNodeKind.source, GraphEdgeKind.trouve_sur),
        (GraphNodeKind.utilisateur, GraphNodeKind.relation, GraphEdgeKind.relation),
    }
    # L'e-mail est trouvé sur deux sources : deux arêtes « trouve_sur ».
    (email,) = (n for n in par_type[GraphNodeKind.attribut] if n.label == "email")
    assert sum(1 for a in fiche.graph.edges if a.source == email.id) == 2


def test_graph_labels_are_codes_never_values(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", trouves=identifiants),
                   trouvaille("f2", domaine="code.example"))
    labels = " ".join(n.label for n in fiche.graph.nodes).casefold()
    for valeur in VALEURS:
        assert valeur.casefold() not in labels
    assert "service_utilise:depot_code" in labels
    assert "centre_interet:technologie" in labels


# --- Persona masquée pour B6 -----------------------------------------------------------


def test_masked_persona_holds_tokens_and_codes_only(identifiants) -> None:
    deux_emails = [*identifiants, ident(IdentifierKind.email, "second@exemple.test")]
    fiche = _fiche(deux_emails,
                   trouvaille("f1", extrait="<USER_PERSON> <OTHER_PERSON_1>",
                              trouves=deux_emails),
                   trouvaille("f2", domaine="code.example", extrait="<USER_PERSON>"))
    vue = vue_masquee(fiche)
    assert vue.jetons == ("<USER_PERSON>", "<USER_EMAIL>", "<USER_EMAIL_2>", "<USER_PHONE>",
                          "<USER_HANDLE>")
    assert vue.attributs_sans_jeton == (K.ville, K.employeur, K.etablissement)
    assert vue.centres_interet == (InterestCategory.technologie,)
    assert vue.services == (ServiceCategory.depot_code,)
    assert vue.relations == {"PERSON": 1}
    assert set(vue.scenarios) == set(S)
    texte = repr(vue.en_dict()).casefold()
    for valeur in VALEURS:
        assert valeur.casefold() not in texte
    assert not any(a.identifier_ref and a.identifier_ref in texte for a in fiche.attributes)


def test_masked_tokens_pass_the_gateway_token_policy(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", trouves=identifiants))
    assert _jetons_valides(" ".join(vue_masquee(fiche).jetons))


def test_masked_persona_dict_is_plain_data(identifiants) -> None:
    vue = vue_masquee(_fiche(identifiants, trouvaille("f1")))
    donnees = vue.en_dict()
    assert set(donnees) == {"jetons", "attributs_sans_jeton", "centres_interet", "services",
                            "relations", "scenarios"}
    assert all(isinstance(j, str) for j in donnees["jetons"])
