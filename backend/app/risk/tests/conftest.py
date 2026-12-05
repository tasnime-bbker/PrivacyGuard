"""Fixtures pour les tests du score de risque (données inventées).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import pytest

from app.contracts_models import ErScore
from app.er import DecisionEr, ResultatEr


def _er(decision: DecisionEr, probability: float) -> ResultatEr:
    return ResultatEr(
        er=ErScore(probability=probability, signals={}),
        decision=decision,
        contributions=(),
    )


@pytest.fixture
def er_confirme() -> ResultatEr:
    return _er(DecisionEr.confirme, 0.9)


@pytest.fixture
def er_a_revoir() -> ResultatEr:
    return _er(DecisionEr.a_revoir, 0.6)


@pytest.fixture
def er_rejete() -> ResultatEr:
    return _er(DecisionEr.rejete, 0.1)
