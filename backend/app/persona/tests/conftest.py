"""Fixtures du paquet persona (données inventées : voir `donnees.py`)."""

from __future__ import annotations

import pytest

from app.contracts_models import VerifiedIdentifier
from app.persona.tests.donnees import identifiants_verifies


@pytest.fixture
def identifiants() -> list[VerifiedIdentifier]:
    return identifiants_verifies()
