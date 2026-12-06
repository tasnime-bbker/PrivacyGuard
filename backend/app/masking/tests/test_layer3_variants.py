"""Couche 3 — variantes connues de l'utilisateur (translittération, arabizi).

Déterministe, sans modèle : c'est la couche qui rattrape l'unique cas que ni
Presidio ni GLiNER ne prennent correctement (arabizi). On la teste donc avec
GLiNER DÉSACTIVÉ, pour isoler son apport propre.
"""

from __future__ import annotations

from app.masking import mask


def test_arabizi_exact_variant_is_masked(user_identifiers) -> None:
    # Variante arabizi exacte, présente dans les identifiants vérifiés.
    text = "Pseudo insta : sa7ar bou9ares, dispo le soir."
    masked, mapping = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert "sa7ar bou9ares" not in masked
    assert "<USER_PERSON>" in masked
    assert any(value == "sa7ar bou9ares" for value in mapping.values())


def test_arabizi_contracted_variant_is_masked(user_identifiers) -> None:
    # Arabizi contracté « sa7ar b9ares » (≠ de la variante connue « sa7ar bou9ares ») :
    # seule la comparaison floue de la couche 3 peut le rattraper sans GLiNER.
    text = "Arabizi sur Instagram : sa7ar b9ares, tel 20123456."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert "sa7ar b9ares" not in masked
    assert "<USER_PERSON>" in masked


def test_user_phone_masked_in_every_format(user_identifiers) -> None:
    # Le téléphone de l'utilisateur, décliné dans ses formats réels.
    for value in ("20 123 456", "20.123.456", "20123456", "00216 20 123 456"):
        text = f"Appelez le {value} svp."
        masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False)
        assert value not in masked, f"format non masqué : {value}"
        assert "USER_PHONE" in masked


def test_standard_arabic_name_is_masked(user_identifiers) -> None:
    text = "صاحبة الحساب: سحر بوقارس تعمل في تونس."
    masked, _ = mask(text, user_identifiers, lang="ar", use_gliner=False)
    assert "سحر بوقارس" not in masked
    assert "<USER_PERSON>" in masked
