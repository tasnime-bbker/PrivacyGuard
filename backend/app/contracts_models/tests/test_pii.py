"""Tests du détecteur de données en clair (pii.py)."""

from __future__ import annotations

import pytest

from app.contracts_models.pii import (
    contains_cleartext_pii,
    find_cleartext_email,
    find_cleartext_phone,
)


def test_detects_email() -> None:
    assert find_cleartext_email("écris à alice@example.com stp") == "alice@example.com"


def test_no_email_in_masked_text() -> None:
    assert find_cleartext_email("contacte [EMAIL_1] stp") is None


@pytest.mark.parametrize(
    "text",
    [
        "appelle le 20 123 456",       # national tunisien espacé
        "num 20.123.456",              # national pointé
        "num 20123456",                # national compact
        "appelle 00216 20 123 456",    # international via 00
        "appelle +216 20 123 456",     # international via +
        "fixe FR 01 23 45 67 89",      # français 10 chiffres
    ],
)
def test_detects_phone_formats(text: str) -> None:
    assert find_cleartext_phone(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "appelle le [PHONE_1] stp",    # jeton masqué
        "réunion en 2019 puis 2024",   # années isolées, pas un numéro
        "chambre 42",                  # nombre court
    ],
)
def test_ignores_non_phone(text: str) -> None:
    assert find_cleartext_phone(text) is None


def test_contains_cleartext_pii_combined() -> None:
    assert contains_cleartext_pii("[PERSON_1] vit à [LOCATION_1]") is None
    assert contains_cleartext_pii("mail: bob@example.org") == "bob@example.org"
