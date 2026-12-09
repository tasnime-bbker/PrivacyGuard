"""`SimulationMessage.user_id` : un UUID de compte est un identifiant opaque.

Même défaut que `RiskAssessment.user_id` : le motif de téléphone franchit les tirets,
et l'utilisateur local (UUID nul) comme une part des UUID de compte étaient refusés.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts_models import SimulationMessage
from app.contracts_models.pii import is_canonical_uuid

EXEMPLE = (Path(__file__).resolve().parents[4] / "docs" / "contrats" / "exemples" /
           "simulation.v1.message.json")


def _avec_user(valeur: str) -> str:
    m = json.loads(EXEMPLE.read_text(encoding="utf-8"))
    m["user_id"] = valeur
    return json.dumps(m)


@pytest.mark.parametrize("valeur", [
    str(uuid.UUID(int=0)),
    "00000000-0000-0000-0000-00000000b001",
    "12345678-1234-4234-9234-123456789012",
])
def test_uuid_de_compte_accepte(valeur: str) -> None:
    assert SimulationMessage.model_validate_json(_avec_user(valeur)).user_id == valeur


@pytest.mark.parametrize("valeur", ["21620000111", "12345678-1234-4234-9234-1234567890123"])
def test_autre_valeur_toujours_controlee(valeur: str) -> None:
    with pytest.raises(ValidationError, match="en clair"):
        SimulationMessage.model_validate_json(_avec_user(valeur))


@pytest.mark.parametrize(("valeur", "attendu"), [
    (str(uuid.UUID(int=0)), True),
    ("ABCDEF01-1234-4234-9234-123456789012", True),
    (" 12345678-1234-4234-9234-123456789012", False),
    ("12345678123442349234123456789012", False),
    ("+216 20 000 111", False),
])
def test_is_canonical_uuid(valeur: str, attendu: bool) -> None:
    assert is_canonical_uuid(valeur) is attendu
