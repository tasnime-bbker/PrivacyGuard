"""Noms de tiers : masqués après `mask()`, en mode local comme externe.

Le masquage (`use_gliner=False`) ne garde que les identifiants de l'utilisateur et les
formes fixes ; une personne tierce restait en clair. La NER spaCy déjà installée la
remplace par `<OTHER_PERSON_n>` (même nom → même jeton), sans toucher aux jetons.

Noms INVENTÉS uniquement. La première partie double le détecteur (tourne sans spaCy) ;
la seconde utilise les vrais modèles et se saute s'ils ne sont pas installés.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from app.contracts_models import IdentifierKind, VerifiedIdentifier

from ..masquage import masquer_tiers, masqueur_nom_seul, masqueur_reel
from .conftest import QUAND, USER

NOM = "Lina Testeur"
EMAIL = "lina.testeur@exemple.test"


def _vi(kind: IdentifierKind, value: str) -> VerifiedIdentifier:
    return VerifiedIdentifier(user_id=USER, kind=kind, value=value, verified_at=QUAND,
                              method="test")


@pytest.fixture
def ids() -> list[VerifiedIdentifier]:
    return [_vi(IdentifierKind.name, NOM), _vi(IdentifierKind.email, EMAIL)]


def detecteur(*noms: str):
    """Faux détecteur : renvoie les empans de chaque nom donné (toutes occurrences)."""
    def personnes(texte: str, lang: str) -> list[tuple[int, int]]:
        empans = []
        for nom in noms:
            empans += [(m.start(), m.end()) for m in re.finditer(re.escape(nom), texte)]
        return empans
    return personnes


# --- Remplacement (détecteur doublé) -------------------------------------------------
def test_plusieurs_noms_numerotes_dans_l_ordre() -> None:
    texte = "Merci à Salma Exemplari et Amine Fictouri."
    sortie = masquer_tiers(texte, "fr",
                           personnes=detecteur("Salma Exemplari", "Amine Fictouri"))
    assert sortie == "Merci à <OTHER_PERSON_1> et <OTHER_PERSON_2>."


def test_meme_nom_meme_jeton_casse_comprise() -> None:
    texte = "Salma Exemplari salue Amine Fictouri ; salma exemplari répond."
    sortie = masquer_tiers(texte, "fr", personnes=detecteur(
        "Salma Exemplari", "Amine Fictouri", "salma exemplari"))
    assert sortie == "<OTHER_PERSON_1> salue <OTHER_PERSON_2> ; <OTHER_PERSON_1> répond."


def test_jetons_existants_intacts_et_numerotation_poursuivie() -> None:
    texte = "<USER_PERSON> et <OTHER_PERSON_2> avec Nadia Exemplaire, <USER_EMAIL>."
    sortie = masquer_tiers(texte, "fr", personnes=detecteur("Nadia Exemplaire"))
    assert sortie == "<USER_PERSON> et <OTHER_PERSON_2> avec <OTHER_PERSON_3>, <USER_EMAIL>."


def test_entite_qui_chevauche_un_jeton_ne_le_casse_pas() -> None:
    texte = "Bravo <USER_PERSON> Karim Fictif !"
    sortie = masquer_tiers(texte, "fr", personnes=detecteur("<USER_PERSON> Karim Fictif"))
    assert sortie == "Bravo <USER_PERSON> <OTHER_PERSON_1> !"


def test_entite_reduite_a_un_jeton_ignoree() -> None:
    texte = "Profil de <USER_PERSON>."
    assert masquer_tiers(texte, "fr", personnes=detecteur("<USER_PERSON>")) == texte


def test_texte_sans_nom_inchange() -> None:
    texte = "Le colis est arrivé hier au bureau."
    assert masquer_tiers(texte, "fr", personnes=detecteur()) == texte


def test_empans_hors_bornes_ou_vides_ignores() -> None:
    texte = "Rien ici."
    assert masquer_tiers(texte, "fr", personnes=lambda t, lang: [(3, 3), (-1, 2), (5, 99)]) == texte


# --- Branchement dans les deux masqueurs ---------------------------------------------
class _Doublures:
    def gate(self, texte, identifiants):
        trouves = [SimpleNamespace(kind=i.kind.value, value=i.value) for i in identifiants
                   if i.value in texte]
        return trouves or None

    def mask(self, texte, identifiants, *, lang, use_gliner):
        for i in sorted(identifiants, key=lambda i: -len(i.value)):
            texte = texte.replace(i.value, "<USER_PERSON>")
        return texte, {}


def test_masqueur_reel_masque_les_tiers(ids) -> None:
    d = _Doublures()
    sortie = masqueur_reel(f"{NOM} remercie Salma Exemplari.", ids, "fr", portillon=d.gate,
                           masque=d.mask, personnes=detecteur("Salma Exemplari"))
    assert sortie is not None
    assert sortie.texte == "<USER_PERSON> remercie <OTHER_PERSON_1>."
    assert sortie.retrouves == (0,)


def test_masqueur_nom_seul_masque_les_tiers(ids) -> None:
    d = _Doublures()
    sortie = masqueur_nom_seul("Merci à Lina et à Amine Fictouri.", ids, "fr",
                               portillon=d.gate, masque=d.mask,
                               personnes=detecteur("Amine Fictouri"))
    assert sortie is not None
    assert sortie.texte == "Merci à <USER_PERSON> et à <OTHER_PERSON_1>."
    assert sortie.retrouves == (0,)


def test_langue_transmise_au_detecteur(ids) -> None:
    d, vues = _Doublures(), []

    def personnes(texte, lang):
        vues.append(lang)
        return []

    masqueur_reel(f"{NOM} here.", ids, "en", portillon=d.gate, masque=d.mask, personnes=personnes)
    masqueur_reel(f"{NOM} هنا.", ids, "ar", portillon=d.gate, masque=d.mask, personnes=personnes)
    assert vues == ["en", "fr"]  # même repli de langue que le masquage


def test_sans_donnee_utilisateur_le_detecteur_n_est_pas_appele(ids) -> None:
    d = _Doublures()

    def personnes(texte, lang):  # pragma: no cover - ne doit pas être appelé
        raise AssertionError("détecteur appelé")

    assert masqueur_reel("Salma Exemplari seule.", ids, "fr", portillon=d.gate, masque=d.mask,
                         personnes=personnes) is None


# --- Vrais modèles spaCy -------------------------------------------------------------
def _modeles_installes() -> bool:
    try:
        import spacy.util
    except ImportError:
        return False
    return all(spacy.util.is_package(m) for m in ("fr_core_news_md", "en_core_web_md"))


reel = pytest.mark.skipif(not _modeles_installes(), reason="modèles spaCy absents")


@reel
def test_spacy_plusieurs_noms_francais() -> None:
    sortie = masquer_tiers("Merci à Salma Exemplari et Amine Fictouri pour la sortie.", "fr")
    assert sortie == "Merci à <OTHER_PERSON_1> et <OTHER_PERSON_2> pour la sortie."


@reel
def test_spacy_nom_en_minuscules() -> None:
    sortie = masquer_tiers("yassine testouri a aimé la publication de <USER_PERSON>", "fr")
    assert "yassine" not in sortie.casefold() and "testouri" not in sortie.casefold()
    assert sortie.endswith("<USER_PERSON>")
    assert "<OTHER_PERSON_1>" in sortie


@reel
def test_spacy_noms_anglais() -> None:
    sortie = masquer_tiers("Thanks to Brandon Testwell and Olivia Mockridge for the photos.", "en")
    assert sortie == "Thanks to <OTHER_PERSON_1> and <OTHER_PERSON_2> for the photos."


@reel
def test_spacy_jetons_deja_presents() -> None:
    texte = "Bravo <USER_PERSON> ! Commentaire de <OTHER_PERSON_1> et de Nadia Exemplaire."
    assert masquer_tiers(texte, "fr") == (
        "Bravo <USER_PERSON> ! Commentaire de <OTHER_PERSON_1> et de <OTHER_PERSON_2>.")


@reel
@pytest.mark.parametrize(("texte", "lang"), [
    ("Le colis est arrivé hier au bureau.", "fr"),
    ("Profil de <USER_PERSON>, joignable à <USER_EMAIL>, pseudo <USER_HANDLE>.", "fr"),
    ("The parcel arrived yesterday at the office.", "en"),
])
def test_spacy_texte_sans_nom_inchange(texte, lang) -> None:
    assert masquer_tiers(texte, lang) == texte
