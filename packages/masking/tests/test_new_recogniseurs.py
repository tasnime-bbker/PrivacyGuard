"""Recogniseurs ajoutés en semaine 3 bis : adresses, arabizi (tiers), pseudonymes.

Tous testés avec GLiNER désactivé, pour isoler l'apport propre de la couche 1.
"""

from __future__ import annotations

from masking import mask


def test_address_fr_is_masked(user_identifiers) -> None:
    text = "Adresse : 12 rue de Carthage. Téléphone : 20 123 456."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert "12 rue de Carthage" not in masked
    assert "ADDRESS" in masked


def test_address_ar_is_masked(user_identifiers) -> None:
    text = "العنوان: 12 نهج قرطاج. الهاتف: 20 123 456."
    masked, _ = mask(text, user_identifiers, lang="ar", use_gliner=False)
    assert "12 نهج قرطاج" not in masked
    assert "ADDRESS" in masked


def test_city_alone_is_not_masked(user_identifiers) -> None:
    # Une ville seule n'est pas une donnée personnelle : elle reste visible.
    text = "Elle habite à Sousse depuis 2019."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert "Sousse" in masked


def test_arabizi_heuristic_toggles_third_party(user_identifiers) -> None:
    # Nom arabizi d'un TIERS (inconnu de la couche 3) : rattrapé seulement par
    # l'heuristique arabizi de la couche 1.
    text = "Témoignage recueilli auprès de sou3ad la3roussi, voisine."
    with_heur, _ = mask(text, user_identifiers, lang="fr", use_gliner=False, use_arabizi=True)
    without_heur, _ = mask(text, user_identifiers, lang="fr", use_gliner=False, use_arabizi=False)
    assert "sou3ad la3roussi" not in with_heur
    assert "sou3ad la3roussi" in without_heur


def test_arabizi_heuristic_ignores_non_name_tokens(user_identifiers) -> None:
    # Un chiffre initial (7ayet) ou un numéro ne doit pas être pris pour un nom.
    text = "Slogan : 7ayet tounsiya, appelez le 20123456."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False, use_arabizi=True)
    assert "7ayet" in masked  # chiffre non interne : pas un nom arabizi


def test_handle_recognisers_toggle(user_identifiers) -> None:
    text = "Profil (@photo_nord) et pseudo contact_pro sur le forum."
    with_h, _ = mask(text, user_identifiers, lang="fr", use_gliner=False, use_handle=True)
    without_h, _ = mask(text, user_identifiers, lang="fr", use_gliner=False, use_handle=False)
    assert "@photo_nord" not in with_h and "contact_pro" not in with_h
    assert "photo_nord" in without_h and "contact_pro" in without_h


def test_handle_at_does_not_swallow_email_domain(user_identifiers) -> None:
    # Le « @ » d'un e-mail ne doit pas déclencher un pseudonyme sur le domaine.
    text = "Courriel : sahar.bougares@example.com."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False, use_handle=True)
    assert "example.com" not in masked
    assert "<USER_EMAIL>" in masked
    assert "HANDLE" not in masked
