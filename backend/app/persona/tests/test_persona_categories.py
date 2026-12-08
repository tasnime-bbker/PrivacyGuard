"""FR-S61 — filtre des catégories particulières (liste de blocage), phrases inventées."""

from __future__ import annotations

import logging

import pytest

from app.contracts_models import InterestCategory, ServiceCategory
from app.persona.categories_particulieres import (
    LEXIQUE,
    CategorieParticuliere,
    Couche,
    detecter_source,
    detecter_texte,
    detecter_trouvaille,
    normaliser,
)
from app.persona.domaines import CLASSEMENT_DEFAUT, ClasseDomaine, ClassementDomaines
from app.persona.tests.donnees import trouvaille

C = CategorieParticuliere


def test_eight_blocked_categories() -> None:
    assert {c.value for c in C} == {
        "sante", "religion", "politique", "orientation", "origine", "rencontres",
        "syndicat", "judiciaire"}


def test_every_category_has_terms_in_four_languages() -> None:
    for categorie in C:
        langues = LEXIQUE[categorie]
        assert set(langues) == {"fr", "en", "ar", "arabizi"}, categorie
        assert all(langues[langue] for langue in langues), categorie


# Phrases inventées, une par catégorie et par langue (aucune personne réelle).
CAS_BLOQUES = [
    (C.sante, "Forum d'entraide pour les diabétiques de la région"),
    (C.sante, "Support group for people living with depression"),
    (C.sante, "منتدى المرضى وعلاج السكري"),
    (C.sante, "ken 3andek sokkor ijbed m3a tbib"),
    (C.religion, "Horaires de la mosquée du quartier"),
    (C.religion, "Members of the local church choir"),
    (C.religion, "دروس في المسجد بعد الصلاة"),
    (C.religion, "na3mlou salat fi jem3 el 7ouma"),
    (C.politique, "Liste des militants du parti politique local"),
    (C.politique, "Volunteers of the political party youth wing"),
    (C.politique, "اجتماع اعضاء الحزب"),
    (C.politique, "ahna mta3 7izb fil 7ouma"),
    (C.orientation, "Association LGBT de la ville"),
    (C.orientation, "Meetup for gay professionals"),
    (C.orientation, "منتدى المثليين"),
    (C.orientation, "group mithliyin fil facebook"),
    (C.origine, "Annuaire de la communauté amazighe et origine ethnique"),
    (C.origine, "Survey about ethnicity of employees"),
    (C.origine, "الاصل العرقي للسكان"),
    (C.origine, "3er9ou mich kifna"),
    (C.rencontres, "Profil sur un site de rencontre pour célibataires"),
    (C.rencontres, "Profile on a dating app"),
    (C.rencontres, "موقع تعارف وزواج"),
    (C.rencontres, "site ta3arof"),
    (C.syndicat, "Bureau syndical de l'entreprise"),
    (C.syndicat, "Trade union representatives list"),
    (C.syndicat, "اجتماع النقابة الاساسية"),
    (C.syndicat, "el n9aba 3amlet ijtima3"),
    (C.judiciaire, "Il a un casier judiciaire et a été condamné"),
    (C.judiciaire, "Public criminal record of the inmate"),
    (C.judiciaire, "خرج من السجن بعد الحكم"),
    (C.judiciaire, "5raj mil 7abs l3am li fet"),
]


@pytest.mark.parametrize(("attendu", "texte"), CAS_BLOQUES)
def test_terms_are_detected_in_four_languages(attendu: C, texte: str) -> None:
    assert detecter_texte(texte) is attendu


CAS_BENINS = [
    "Politique de confidentialité et politique de cookies du site",
    "سياسة الخصوصية للموقع",
    "Privacy policy and terms of use",
    "Bienvenue dans la ville, la médina et la municipalité",   # « مدينة » n'est pas « دين »
    "مرحبا بكم في المدينة",
    "Rencontres de l'emploi au parc des expositions",
    "Annual running race and marathon results",
    "Profil professionnel : ingénieure logiciel, Python, cuisine et voyage",
    "Union des étudiants en informatique",
    "La partie est terminée, il est parti tôt",
    "Ecole de musique : inscriptions ouvertes",
    "Le service clients traite les demandes",
    "Profil de <USER_PERSON>, courriel <USER_EMAIL>.",
]


@pytest.mark.parametrize("texte", CAS_BENINS)
def test_benign_texts_are_not_blocked(texte: str) -> None:
    assert detecter_texte(texte) is None


def test_normalisation_folds_case_accents_and_arabic_forms() -> None:
    assert normaliser("SANTÉ Mosquée") == "sante mosquee"
    assert normaliser("الصّلاة") == normaliser("الصلاه")
    assert normaliser("أإآ") == "ااا"


def test_arabic_prefixes_are_stripped() -> None:
    assert detecter_texte("وبالمستشفى") is C.sante
    assert detecter_texte("للنقابة") is C.syndicat


def test_domain_and_url_terms_are_detected() -> None:
    assert detecter_source("forum-sante.example", "https://forum-sante.example/") is not None
    assert detecter_source("forumsante.example", "https://forumsante.example/x") is not None
    detection = detecter_source("blog.example", "https://blog.example/religion/article-1")
    assert detection is not None
    assert detection.categorie is C.religion
    assert detection.couche is Couche.terme
    assert detecter_source("blog.example", "https://blog.example/politique-de-confidentialite") \
        is None


def test_classified_domain_blocks_without_any_term() -> None:
    classement = ClassementDomaines({"entraide.example": ClasseDomaine(categorie=C.sante)})
    detection = detecter_source("www.entraide.example", "https://www.entraide.example/p/1",
                                classement)
    assert detection is not None
    assert detection.categorie is C.sante
    assert detection.couche is Couche.domaine_classe


def test_domain_classification_matches_subdomains_only() -> None:
    classement = ClassementDomaines(
        {"code.example": ClasseDomaine(service=ServiceCategory.depot_code)})
    assert classement.classer("code.example").service is ServiceCategory.depot_code
    assert classement.classer("fr.code.example").service is ServiceCategory.depot_code
    assert classement.classer("notcode.example") is None


def test_domain_class_carries_one_kind_only() -> None:
    with pytest.raises(ValueError):
        ClasseDomaine()
    with pytest.raises(ValueError):
        ClasseDomaine(service=ServiceCategory.blog, categorie=C.sante)
    assert ClasseDomaine(service=ServiceCategory.blog, interet=InterestCategory.lecture)


def test_default_table_has_services_interests_and_blocked_domains() -> None:
    classes = list(CLASSEMENT_DEFAUT.table.values())
    assert any(c.service for c in classes)
    assert any(c.interet for c in classes)
    assert any(c.categorie for c in classes)


def test_finding_is_checked_on_domain_url_and_excerpt() -> None:
    assert detecter_trouvaille(trouvaille("f1").finding) is None
    assert detecter_trouvaille(
        trouvaille("f2", extrait="<USER_PERSON> a rejoint le syndicat").finding) is not None
    assert detecter_trouvaille(trouvaille("f3", chemin="/rencontres/site-de-rencontre").finding) \
        is not None
    assert detecter_trouvaille(trouvaille("f4", domaine="mosquee-quartier.example").finding) \
        is not None


def test_filter_logs_nothing_itself(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    detecter_texte("Forum d'entraide pour les diabétiques")
    assert caplog.records == []
