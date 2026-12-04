"""Portillon d'occurrence (FR-S31) : rien n'est analysé sans donnée de l'utilisateur."""

from __future__ import annotations

from app.masking import occurrence_gate


def test_gate_passes_when_user_data_present(captures, user_identifiers) -> None:
    # cap_0001 mentionne le nom de l'utilisateur : le portillon laisse passer.
    capture, _ = captures[0]
    result = occurrence_gate(capture["raw_text"], user_identifiers)
    assert result is not None
    assert len(result) >= 1


def test_gate_blocks_when_no_user_data(user_identifiers) -> None:
    # Aucune donnée de l'utilisateur : le document ne doit aller nulle part.
    text = "Météo à Lyon demain : ciel dégagé, 15 degrés, vent faible venant du nord."
    assert occurrence_gate(text, user_identifiers) is None


def test_gate_matches_fuzzy_variant(user_identifiers) -> None:
    # Variante accentuée du nom : la comparaison floue (rapidfuzz) doit la retrouver.
    text = "Un article évoque Sahar Bougarès, diplômée de Tunis, sans autre précision."
    assert occurrence_gate(text, user_identifiers) is not None


def test_gate_matches_phone_in_any_format(user_identifiers) -> None:
    # Le téléphone de l'utilisateur, écrit dans un format différent de la référence.
    text = "Rappel : le standard est joignable au 20.123.456 toute la journée."
    assert occurrence_gate(text, user_identifiers) is not None
