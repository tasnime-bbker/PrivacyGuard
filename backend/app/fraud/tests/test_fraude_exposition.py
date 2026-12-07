"""Corrélation avec l'exposition (FR-D07) : source probable, sans valeur ni point."""

from __future__ import annotations

from app.contracts_models import CaptureMode, FindingCategory, FindingStatus
from app.fraud.exposition import AUCUNE_EXPOSITION, ExpositionFixe, correler, types_cites


def test_types_cited_only_user_tokens() -> None:
    texte = "<USER_EMAIL> <USER_PHONE_2> <OTHER_PERSON_1> <USER_PERSON>"
    assert types_cites(texte) == {"EMAIL", "PHONE", "PERSON"}


def test_no_user_token_no_exposure(fabrique_trouvaille) -> None:
    source = ExpositionFixe((fabrique_trouvaille("f1", "tel <USER_PHONE>"),))
    assert correler("appel de <OTHER_PHONE_1>", source) == []


def test_match_on_common_identifier_type(fabrique_trouvaille) -> None:
    source = ExpositionFixe((
        fabrique_trouvaille("f1", "contact : <USER_PHONE>"),
        fabrique_trouvaille("f2", "pseudo <USER_HANDLE>"),
    ))
    matches = correler("Bonjour, rappelez le <USER_PHONE>", source)
    assert [(m.finding_id, m.identifier_type) for m in matches] == [("f1", "PHONE")]
    assert matches[0].category is FindingCategory.contact


def test_only_confirmed_findings(fabrique_trouvaille) -> None:
    source = ExpositionFixe((
        fabrique_trouvaille("f1", "<USER_EMAIL>", statut=FindingStatus.to_review),
        fabrique_trouvaille("f2", "<USER_EMAIL>", statut=FindingStatus.rejected),
    ))
    assert correler("<USER_EMAIL>", source) == []


def test_breach_is_most_probable_source(fabrique_trouvaille) -> None:
    source = ExpositionFixe((
        fabrique_trouvaille("a-page", "<USER_EMAIL>", mode=CaptureMode.public_page),
        fabrique_trouvaille("z-fuite", "<USER_EMAIL>", mode=CaptureMode.breach_api,
                            categorie=FindingCategory.leaked_password),
    ))
    matches = correler("Votre compte <USER_EMAIL>", source)
    assert [m.finding_id for m in matches] == ["z-fuite", "a-page"]


def test_order_is_deterministic(fabrique_trouvaille) -> None:
    trouvailles = (fabrique_trouvaille("f2", "<USER_EMAIL> <USER_PERSON>"),
                   fabrique_trouvaille("f1", "<USER_EMAIL>"))
    a = correler("<USER_PERSON> <USER_EMAIL>", ExpositionFixe(trouvailles))
    b = correler("<USER_PERSON> <USER_EMAIL>", ExpositionFixe(trouvailles[::-1]))
    assert a == b


def test_default_source_is_empty() -> None:
    assert correler("<USER_EMAIL>", AUCUNE_EXPOSITION) == []
