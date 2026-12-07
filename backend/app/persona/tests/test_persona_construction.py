"""FR-S60, FR-S61, FR-S64 — construction déterministe de la fiche (données inventées)."""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime

import pytest

from app.contracts_models import (
    CaptureMode,
    FindingStatus,
    IdentifierKind,
    InterestCategory,
    PersonaAttributeKind,
    PersonaSheet,
    RelationType,
    ServiceCategory,
    VerifiedIdentifier,
)
from app.persona import (
    REGLES_V1,
    REGLES_VERSION,
    MotifRefus,
    PersonaRefusee,
    construire_persona,
    reference_identifiant,
)
from app.persona.domaines import ClasseDomaine, ClassementDomaines
from app.persona.tests.donnees import (
    AUTRE,
    CAPTURE_1,
    CAPTURE_2,
    CLE,
    CLE_AUTRE,
    CONSTRUIT_LE,
    EMAIL,
    EMPLOYEUR,
    TELEPHONE,
    USER,
    VALEURS,
    VILLE,
    horloge,
    ident,
    trouvaille,
)

K = PersonaAttributeKind
CLASSEMENT = ClassementDomaines({
    "code.example": ClasseDomaine(service=ServiceCategory.depot_code,
                                  interet=InterestCategory.technologie),
    "course.example": ClasseDomaine(interet=InterestCategory.sport),
})


def _construire(trouvailles, identifiants, **kw) -> PersonaSheet:
    kw.setdefault("cle", CLE)
    kw.setdefault("horloge", horloge)
    kw.setdefault("classement", CLASSEMENT)
    return construire_persona(USER, trouvailles, identifiants, **kw)


def _par_type(fiche: PersonaSheet) -> dict[PersonaAttributeKind, list]:
    sortie: dict[PersonaAttributeKind, list] = {}
    for attribut in fiche.attributes:
        sortie.setdefault(attribut.kind, []).append(attribut)
    return sortie


# --- Refus (FR-S64) ------------------------------------------------------------------


def test_refused_without_verified_identifier() -> None:
    with pytest.raises(PersonaRefusee) as err:
        _construire([trouvaille("f1")], [])
    assert err.value.motif is MotifRefus.aucun_identifiant_verifie


def test_refused_when_an_identifier_belongs_to_another_user(identifiants) -> None:
    with pytest.raises(PersonaRefusee) as err:
        _construire([trouvaille("f1")], [*identifiants, ident(IdentifierKind.email,
                                                               "autre@exemple.test", AUTRE)])
    assert err.value.motif is MotifRefus.identifiant_autre_utilisateur


def test_refused_when_a_finding_belongs_to_another_user(identifiants) -> None:
    with pytest.raises(PersonaRefusee) as err:
        _construire([trouvaille("f1"), trouvaille("f2", user=AUTRE)], identifiants)
    assert err.value.motif is MotifRefus.trouvaille_autre_utilisateur


@pytest.mark.parametrize("status", [FindingStatus.to_review, FindingStatus.rejected])
def test_refused_for_a_finding_that_is_not_confirmed(identifiants, status) -> None:
    with pytest.raises(PersonaRefusee) as err:
        _construire([trouvaille("f1", status=status)], identifiants)
    assert err.value.motif is MotifRefus.trouvaille_non_confirmee


def test_refused_when_a_matched_identifier_is_not_verified(identifiants) -> None:
    inconnu = ident(IdentifierKind.email, "inconnu@exemple.test")
    with pytest.raises(PersonaRefusee) as err:
        _construire([trouvaille("f1", trouves=[inconnu])], identifiants)
    assert err.value.motif is MotifRefus.identifiant_non_verifie


def test_refusal_message_holds_no_value(identifiants) -> None:
    inconnu = ident(IdentifierKind.email, "inconnu@exemple.test")
    with pytest.raises(PersonaRefusee) as err:
        _construire([trouvaille("f1", trouves=[inconnu])], identifiants)
    assert "inconnu" not in str(err.value)


def test_short_key_and_naive_dates_are_refused(identifiants) -> None:
    with pytest.raises(ValueError):
        _construire([trouvaille("f1")], identifiants, cle=b"court")
    with pytest.raises(ValueError):
        _construire([trouvaille("f1", capture=datetime(2026, 11, 20, 8, 0))], identifiants)


def test_empty_findings_give_an_empty_sheet(identifiants) -> None:
    fiche = _construire([], identifiants)
    assert fiche.user_id == USER
    assert fiche.attributes == []
    assert fiche.built_at == CONSTRUIT_LE
    assert fiche.rules_version == REGLES_VERSION


# --- Attributs (FR-S60) ------------------------------------------------------------------


def test_tokens_and_matched_identifiers_become_attributes(identifiants) -> None:
    ville = next(i for i in identifiants if i.kind is IdentifierKind.city)
    employeur = next(i for i in identifiants if i.kind is IdentifierKind.employer)
    fiche = _construire([
        trouvaille("f1", extrait="<USER_PERSON> joignable au <USER_PHONE>, <USER_HANDLE>.",
                   trouves=[ville, employeur]),
        trouvaille("f2", domaine="code.example", extrait="Compte <USER_EMAIL>."),
    ], identifiants)
    types = _par_type(fiche)
    assert set(types) == {K.nom, K.telephone, K.pseudo, K.ville, K.employeur, K.email,
                          K.service_utilise, K.centre_interet}
    assert types[K.service_utilise][0].service is ServiceCategory.depot_code
    assert types[K.centre_interet][0].interest is InterestCategory.technologie


def test_each_attribute_has_source_date_and_confidence(identifiants) -> None:
    fiche = _construire([
        trouvaille("f1", proba=0.7, capture=CAPTURE_1, mode=CaptureMode.search_api),
        trouvaille("f2", domaine="autre.example", proba=0.95, capture=CAPTURE_2),
    ], identifiants, regles=REGLES_V1)   # v1 : domaines bruts (v2 : test_persona_regles_v2)
    email = _par_type(fiche)[K.email][0]
    assert email.finding_ids == ["f1", "f2"]
    assert email.source_domains == ["annuaire.example", "autre.example"]
    assert email.source_modes == [CaptureMode.public_page, CaptureMode.search_api]
    assert email.observed_at == CAPTURE_2
    assert email.confidence == 0.95


def test_references_are_keyed_hmac_not_plain_hashes(identifiants) -> None:
    fiche = _construire([trouvaille("f1", extrait="Tel <USER_PHONE>")], identifiants)
    ref = _par_type(fiche)[K.telephone][0].identifier_ref
    assert ref == reference_identifiant(CLE, IdentifierKind.phone, TELEPHONE)
    assert ref != hashlib.sha256(b"20000111").hexdigest()
    assert ref != reference_identifiant(CLE_AUTRE, IdentifierKind.phone, TELEPHONE)
    # Même numéro, autre écriture : même référence (forme nationale).
    assert ref == reference_identifiant(CLE, IdentifierKind.phone, "0021620000111")
    # Même valeur, autre type : référence différente.
    assert reference_identifiant(CLE, IdentifierKind.city, VILLE) != \
        reference_identifiant(CLE, IdentifierKind.employer, VILLE)


def test_no_cleartext_value_or_key_in_the_sheet(identifiants) -> None:
    fiche = _construire([
        trouvaille("f1", extrait="<USER_PERSON> <USER_EMAIL> <USER_PHONE> <USER_HANDLE>",
                   trouves=identifiants),
    ], identifiants)
    texte = fiche.model_dump_json().casefold()
    for valeur in VALEURS:
        assert valeur.casefold() not in texte
    assert CLE.decode() * 2 not in texte
    assert "https://" not in texte   # jamais d'URL, le domaine seulement


def test_ambiguous_token_without_explicit_match_is_skipped(identifiants) -> None:
    deux_emails = [*identifiants, ident(IdentifierKind.email, "second@exemple.test")]
    fiche = _construire([trouvaille("f1", extrait="Courriel <USER_EMAIL>.")], deux_emails)
    assert K.email not in _par_type(fiche)
    explicite = next(i for i in deux_emails if i.value == EMAIL)
    fiche = _construire([trouvaille("f1", extrait="Courriel <USER_EMAIL>.",
                                    trouves=[explicite])], deux_emails)
    assert len(_par_type(fiche)[K.email]) == 1


def test_visible_relations_are_counts_and_types_only(identifiants) -> None:
    fiche = _construire([
        trouvaille("f1", extrait="<USER_PERSON> avec <OTHER_PERSON_1> et <OTHER_PERSON_2>, "
                                 "<OTHER_EMAIL_1>"),
        trouvaille("f2", extrait="<USER_PERSON> et <OTHER_PERSON_1> (<OTHER_PERSON_1>)"),
    ], identifiants)
    relations = {r.relation_type: r for r in fiche.relations}
    assert relations[RelationType.PERSON].mentions == 3
    assert relations[RelationType.PERSON].findings == 2
    assert relations[RelationType.EMAIL].mentions == 1
    assert relations[RelationType.EMAIL].findings == 1


def test_build_is_deterministic(identifiants) -> None:
    trouvailles = [trouvaille("f2", domaine="code.example"), trouvaille("f1")]
    premiere = _construire(trouvailles, identifiants)
    seconde = _construire(list(reversed(trouvailles)), list(reversed(identifiants)))
    assert premiere.model_dump_json() == seconde.model_dump_json()


# --- Catégories particulières (FR-S61) ------------------------------------------------------


def test_special_category_finding_is_excluded_entirely(identifiants) -> None:
    fiche = _construire([
        trouvaille("f1"),
        trouvaille("f2", domaine="forum-sante.example", extrait="Compte <USER_PHONE>."),
        trouvaille("f3", extrait="<USER_HANDLE> au syndicat"),
    ], identifiants, regles=REGLES_V1)
    types = _par_type(fiche)
    assert K.telephone not in types and K.pseudo not in types
    assert fiche.excluded_findings == 2
    preuves = {fid for attribut in fiche.attributes for fid in attribut.finding_ids}
    assert preuves == {"f1"}
    domaines = {d for attribut in fiche.attributes for d in attribut.source_domains}
    assert domaines == {"annuaire.example"}
    assert "sante" not in fiche.model_dump_json()


def test_blocked_domain_from_table_is_excluded(identifiants) -> None:
    from app.persona.categories_particulieres import CategorieParticuliere

    classement = ClassementDomaines(
        {"entraide.example": ClasseDomaine(categorie=CategorieParticuliere.sante)})
    fiche = _construire([trouvaille("f1", domaine="entraide.example")], identifiants,
                        classement=classement)
    assert fiche.attributes == []
    assert fiche.excluded_findings == 1


def test_rejection_log_has_coded_motive_only(identifiants, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="app.persona")
    _construire([trouvaille("f9", domaine="forum-sante.example",
                            extrait="Compte <USER_PHONE>, diabète")], identifiants)
    journal = "\n".join(r.getMessage() for r in caplog.records)
    assert "categorie_particuliere" in journal
    for interdit in ("sante", "diab", "forum", "f9", USER, EMPLOYEUR):
        assert interdit not in journal


def test_logs_never_hold_values(identifiants, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="app.persona")
    _construire([trouvaille("f1", trouves=identifiants)], identifiants)
    journal = "\n".join(r.getMessage() for r in caplog.records).casefold()
    assert journal
    for valeur in VALEURS:
        assert valeur.casefold() not in journal


def test_built_at_must_be_utc(identifiants) -> None:
    with pytest.raises(ValueError):
        _construire([], identifiants, horloge=lambda: datetime(2026, 12, 7))
    fiche = _construire([], identifiants, horloge=lambda: datetime(2026, 12, 7, tzinfo=UTC))
    assert fiche.built_at.tzinfo is not None


def test_identifier_objects_are_not_kept(identifiants) -> None:
    fiche = _construire([trouvaille("f1", trouves=identifiants)], identifiants)
    assert not any(isinstance(v, VerifiedIdentifier) for v in vars(fiche).values())


def test_domain_shaped_like_a_phone_is_excluded_not_fatal(identifiants) -> None:
    fiche = _construire([trouvaille("f1"), trouvaille("f2", domaine="20000111.example")],
                        identifiants)
    assert {fid for a in fiche.attributes for fid in a.finding_ids} == {"f1"}
    assert fiche.excluded_findings == 1
