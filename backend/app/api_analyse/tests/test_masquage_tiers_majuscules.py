"""Noms de tiers : complément par majuscules, quand la NER spaCy ne reconnaît pas le nom.

Textes mêlant français et dialecte tunisien en alphabet latin : spaCy rate des noms.
Deux mots ou plus commençant par une majuscule (hors jetons, hors liste d'exclusions :
sigles, écoles, villes, mots de début de phrase…) deviennent `<OTHER_PERSON_n>`. Masquer
un peu trop est acceptable ; laisser un nom ne l'est pas.

Noms INVENTÉS uniquement. Détecteur spaCy doublé (aucun nom) : seul le complément agit,
la suite tourne sans modèle.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.contracts_models import IdentifierKind, VerifiedIdentifier

from ..masquage import masquer_tiers, masqueur_nom_seul, masqueur_reel, noms_en_majuscules
from .conftest import QUAND, USER


def aucun(texte: str, lang: str) -> list[tuple[int, int]]:
    return []


def _masquer(texte: str) -> str:
    return masquer_tiers(texte, "fr", personnes=aucun)


@pytest.mark.parametrize(("texte", "attendu"), [
    ("Major de la formation Master à l'ENSIT. Khouya weld omi kessah Karim Fictouri",
     "Major de la formation Master à l'ENSIT. Khouya weld omi kessah <OTHER_PERSON_1>"),
    ("Sortie m3a Sami Exemplari ce soir", "Sortie m3a <OTHER_PERSON_1> ce soir"),
    ("ya Nour Fictive 3aychek", "ya <OTHER_PERSON_1> 3aychek"),
    ("Mabrouk ya Yassine Testouri 3la el diplome",
     "Mabrouk ya <OTHER_PERSON_1> 3la el diplome"),
    ("Khoya Amine Fictouri rajel w nos", "Khoya <OTHER_PERSON_1> rajel w nos"),
    ("Karim ben Fictouri w Sami Exemplari s7abi",
     "<OTHER_PERSON_1> w <OTHER_PERSON_2> s7abi"),
    ("Sami Exemplari a gagné le tournoi.", "<OTHER_PERSON_1> a gagné le tournoi."),
    ("Merci Mme Salma Exemplari pour tout", "Merci Mme <OTHER_PERSON_1> pour tout"),
    ("Bravo ! Nour Fictive-Testouri est là", "Bravo ! <OTHER_PERSON_1> est là"),
])
def test_noms_de_tiers_masques(texte, attendu) -> None:
    assert _masquer(texte) == attendu


@pytest.mark.parametrize("texte", [
    "Major de la formation Master à l'ENSIT.",
    "Le colis est arrivé hier au bureau.",
    "Inscription en Master à l'Université de Tunis.",
    "Rendez-vous Lundi à Sfax avec l'équipe.",
    "Suivez-nous sur Facebook et Instagram.",
    "Félicitations Mabrouk à tous !",
    "Diplômé de l'ENSIT et de l'INSAT en 2024.",
    "Bravo ! Merci beaucoup.",
    "The meeting is on Monday at the office.",
    "Profil de <USER_PERSON>, joignable à <USER_EMAIL>, pseudo <USER_HANDLE>.",
    "",
])
def test_textes_sans_nom_inchanges(texte) -> None:
    assert _masquer(texte) == texte


def test_jetons_existants_intacts_et_numerotation_poursuivie() -> None:
    texte = "Bravo <USER_PERSON> et <OTHER_PERSON_1>, Sami Exemplari aussi."
    assert _masquer(texte) == "Bravo <USER_PERSON> et <OTHER_PERSON_1>, <OTHER_PERSON_2> aussi."


def test_meme_nom_meme_jeton() -> None:
    texte = "Sortie m3a Sami Exemplari ; Sami Exemplari ja w Nour Fictive zeda"
    assert _masquer(texte) == (
        "Sortie m3a <OTHER_PERSON_1> ; <OTHER_PERSON_1> ja w <OTHER_PERSON_2> zeda")


def test_complement_et_spacy_combines_sans_doublon() -> None:
    texte = "Merci à Salma Exemplari et yassine testouri."

    def spacy_double(t: str, lang: str) -> list[tuple[int, int]]:
        debut = t.index("yassine")
        return [(t.index("Salma"), t.index(" et")), (debut, debut + len("yassine testouri"))]

    assert masquer_tiers(texte, "fr", personnes=spacy_double) == (
        "Merci à <OTHER_PERSON_1> et <OTHER_PERSON_2>.")


def test_empans_du_complement() -> None:
    texte = "Sortie m3a Sami Exemplari ce soir"
    debut = texte.index("Sami")
    assert noms_en_majuscules(texte) == [(debut, debut + len("Sami Exemplari"))]


# --- Branchement dans les deux masqueurs (portillon et masquage doublés) -------------
NOM = "Lina Testeur"


def _vi(kind: IdentifierKind, value: str) -> VerifiedIdentifier:
    return VerifiedIdentifier(user_id=USER, kind=kind, value=value, verified_at=QUAND,
                              method="test")


class _Doublures:
    def gate(self, texte, identifiants):
        trouves = [SimpleNamespace(kind=i.kind.value, value=i.value) for i in identifiants
                   if i.value in texte]
        return trouves or None

    def mask(self, texte, identifiants, *, lang, use_gliner):
        for i in sorted(identifiants, key=lambda i: -len(i.value)):
            texte = texte.replace(i.value, "<USER_PERSON>")
        return texte, {}


def test_masqueur_reel_applique_le_complement() -> None:
    d = _Doublures()
    sortie = masqueur_reel(f"{NOM} : khouya weld omi kessah Karim Fictouri",
                           [_vi(IdentifierKind.name, NOM)], "fr", portillon=d.gate,
                           masque=d.mask, personnes=aucun)
    assert sortie is not None
    assert sortie.texte == "<USER_PERSON> : khouya weld omi kessah <OTHER_PERSON_1>"


def test_masqueur_nom_seul_applique_le_complement() -> None:
    d = _Doublures()
    sortie = masqueur_nom_seul("Merci Lina, m3a Sami Exemplari", [_vi(IdentifierKind.name, NOM)],
                               "fr", portillon=d.gate, masque=d.mask, personnes=aucun)
    assert sortie is not None
    assert sortie.texte == "Merci <USER_PERSON>, m3a <OTHER_PERSON_1>"
