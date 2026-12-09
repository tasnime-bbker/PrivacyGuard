"""`RiskAssessment.user_id` : un UUID de compte est un identifiant opaque.

Le motif de téléphone franchit les tirets : sans exception, l'utilisateur local
(UUID nul) et une part des UUID de compte étaient refusés comme « donnée en clair ».
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts_models import RiskAssessment

EXEMPLE = (Path(__file__).resolve().parents[4] / "docs" / "contrats" / "exemples" /
           "risk.v1.R02.json")


def _avec_user(valeur: str) -> dict:
    d = json.loads(EXEMPLE.read_text(encoding="utf-8"))
    d["user_id"] = valeur
    return d


@pytest.mark.parametrize("valeur", [
    str(uuid.UUID(int=0)),
    "00000000-0000-0000-0000-00000000b001",
    "12345678-1234-4234-9234-123456789012",
    "12345678-1234-4234-9234-123456789012".upper(),
])
def test_uuid_de_compte_accepte(valeur: str) -> None:
    assert RiskAssessment.model_validate_json(json.dumps(_avec_user(valeur))).user_id == valeur


@pytest.mark.parametrize("valeur", [
    "+216 20 000 111",
    "x 12345678-1234-4234-9234-123456789012",   # UUID entouré de texte : contrôle normal
    "12345678-1234-4234-9234-1234567890123",    # pas un UUID canonique
    "personne.fictive@exemple.test",
])
def test_autre_valeur_toujours_controlee(valeur: str) -> None:
    with pytest.raises(ValidationError, match="en clair"):
        RiskAssessment.model_validate_json(json.dumps(_avec_user(valeur)))
