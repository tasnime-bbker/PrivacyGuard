"""Règles persona-v2 : minimisation structurelle des sources (RGPD art. 5 ; FR-S61).

Un domaine n'apparaît dans la fiche (preuves, graphe) que s'il est dans la liste
d'autorisation (classement, catégorie non bloquée), sous la forme de SON ENTRÉE ; sinon
il devient `site_non_classe`. Jamais de chemin. Données inventées.
"""

from __future__ import annotations

import pytest

from app.contracts_models import (
    UNCLASSIFIED_SOURCE,
    GraphNodeKind,
    InterestCategory,
    PersonaAttributeKind,
    PersonaSheet,
    ServiceCategory,
)
from app.persona import (
    REGLES,
    REGLES_V1,
    REGLES_V2,
    REGLES_VERSION,
    SourceExpositionPersona,
    construire_persona,
)
from app.persona.domaines import CLASSEMENT_DEFAUT, ClasseDomaine, ClassementDomaines
from app.persona.tests.donnees import CLE, USER, horloge, trouvaille

K = PersonaAttributeKind
CLASSEMENT = ClassementDomaines({
    "code.example": ClasseDomaine(service=ServiceCategory.depot_code,
                                  interet=InterestCategory.technologie),
    "club.example": ClasseDomaine(interet=InterestCategory.sport),
})


def _fiche(identifiants, *trouvailles, regles: str = REGLES_V2,
           classement: ClassementDomaines = CLASSEMENT) -> PersonaSheet:
    return construire_persona(USER, list(trouvailles), identifiants, cle=CLE, horloge=horloge,
                              classement=classement, regles=regles)


def _domaines(fiche: PersonaSheet) -> set[str]:
    return {d for a in fiche.attributes for d in a.source_domains}


def _labels_sources(fiche: PersonaSheet) -> set[str]:
    return {n.label for n in fiche.graph.nodes if n.kind is GraphNodeKind.source}


def test_v2_is_the_default_and_v1_stays_available() -> None:
    assert REGLES == (REGLES_V1, REGLES_V2) == ("persona-v1", "persona-v2")
    assert REGLES_VERSION == REGLES_V2


def test_unknown_rules_are_refused(identifiants) -> None:
    with pytest.raises(ValueError, match="règles"):
        _fiche(identifiants, trouvaille("f1"), regles="persona-v9")


def test_rules_version_is_recorded(identifiants) -> None:
    assert _fiche(identifiants, trouvaille("f1")).rules_version == "persona-v2"
    assert _fiche(identifiants, trouvaille("f1"), regles=REGLES_V1).rules_version == "persona-v1"


def test_unclassified_domain_becomes_generic_label(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="petit-forum.example"),
                   trouvaille("f2", domaine="autre-forum.example"))
    assert _domaines(fiche) == {UNCLASSIFIED_SOURCE}
    assert _labels_sources(fiche) == {UNCLASSIFIED_SOURCE}
    texte = fiche.model_dump_json()
    assert "petit-forum" not in texte and "autre-forum" not in texte
    # La preuve reste : identifiants opaques des trouvailles (FR-S60).
    email = next(a for a in fiche.attributes if a.kind is K.email)
    assert email.finding_ids == ["f1", "f2"]


def test_allow_listed_domain_is_shown_as_its_entry(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="code.example"),
                   trouvaille("f2", domaine="sous-domaine-revelateur.code.example"))
    assert _domaines(fiche) == {"code.example"}
    assert "sous-domaine-revelateur" not in fiche.model_dump_json()


def test_mixed_sources_keep_allowed_and_generic(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="code.example"),
                   trouvaille("f2", domaine="inconnu.example"))
    email = next(a for a in fiche.attributes if a.kind is K.email)
    assert email.source_domains == ["code.example", UNCLASSIFIED_SOURCE]
    assert _labels_sources(fiche) == {"code.example", UNCLASSIFIED_SOURCE}


def test_default_table_entries_are_shown_under_v2(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="fr.linkedin.com"),
                   classement=CLASSEMENT_DEFAUT)
    assert _domaines(fiche) == {"linkedin.com"}


def test_v1_keeps_raw_domains(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="petit-forum.example"),
                   regles=REGLES_V1)
    assert _domaines(fiche) == {"petit-forum.example"}


@pytest.mark.parametrize("regles", [REGLES_V1, REGLES_V2])
def test_never_any_url_path(identifiants, regles: str) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="code.example",
                                            chemin="/chemin-tres-revelateur/page"),
                   trouvaille("f2", domaine="inconnu.example", chemin="/autre-chemin-secret"),
                   regles=regles)
    texte = fiche.model_dump_json()
    assert "chemin-tres-revelateur" not in texte
    assert "autre-chemin-secret" not in texte
    assert "/" not in "".join(_domaines(fiche) | _labels_sources(fiche))


def test_interests_and_services_only_from_allowed_domains(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="club.example"),
                   trouvaille("f2", domaine="inconnu.example"),
                   trouvaille("f3", domaine="forum-sante.example"))
    interets = [a for a in fiche.attributes if a.kind is K.centre_interet]
    assert [(a.interest, a.finding_ids) for a in interets] == [(InterestCategory.sport, ["f1"])]
    assert not any(a.kind is K.service_utilise for a in fiche.attributes)
    assert fiche.excluded_findings == 1


def test_blocked_finding_on_allowed_domain_gives_no_code(identifiants) -> None:
    fiche = _fiche(identifiants, trouvaille("f1", domaine="club.example",
                                            extrait="<USER_PERSON> au syndicat"))
    assert fiche.attributes == []
    assert fiche.excluded_findings == 1


def test_same_identifiers_under_both_rules(identifiants) -> None:
    trouvailles = [trouvaille("f1", domaine="inconnu.example", trouves=identifiants),
                   trouvaille("f2", domaine="code.example")]
    v1 = _fiche(identifiants, *trouvailles, regles=REGLES_V1)
    v2 = _fiche(identifiants, *trouvailles)
    def cles(f):
        return [(a.kind, a.identifier_ref, a.interest, a.service, a.finding_ids)
                for a in f.attributes]
    assert cles(v1) == cles(v2)
    assert v1.scenarios == v2.scenarios


def test_exposure_source_works_with_v2(identifiants) -> None:
    t = trouvaille("f1", domaine="inconnu.example")
    fiche = _fiche(identifiants, t)
    assert [f.id for f in SourceExpositionPersona(fiche, [t.finding]).trouvailles()] == ["f1"]


def test_classement_entry_lookup() -> None:
    assert CLASSEMENT.entree("a.b.code.example")[0] == "code.example"
    assert CLASSEMENT.entree("inconnu.example") is None
