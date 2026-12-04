"""Recogniseur d'adresses précises (couche 1) et garde-fou pseudo/e-mail.

Une adresse (numéro + voie) identifie une personne et doit être masquée, à la
différence d'une ville. Tests avec GLiNER désactivé, pour isoler la couche 1.
"""

from __future__ import annotations

from app.masking import mask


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


def test_email_is_not_broken_into_a_handle(user_identifiers) -> None:
    # La partie locale d'un e-mail ressemble à un pseudo ; elle ne doit pas fuir
    # ni laisser le domaine visible : l'empan e-mail prime (un seul <USER_EMAIL>).
    text = "Courriel : sahar.bougares@example.com."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert "example.com" not in masked
    assert "sahar.bougares" not in masked
    assert "<USER_EMAIL>" in masked
