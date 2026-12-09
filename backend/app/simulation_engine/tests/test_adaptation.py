"""Difficulté adaptative (FR-P10, bonus) : fonction pure, bornes 1 et 5.

`niveau_suivant(historique, niveau_actuel)` :
- deux « signale » consécutifs à la fin de l'historique → +1 ;
- un « clique » en dernier → -1 ;
- sinon inchangé.
Le lien avec le profil du Tutor reste une limite publiée.
"""

from __future__ import annotations

import logging

import pytest

from app.contracts_models.simulation import DebriefOutcome

from .outils import charger

S, C, IG = DebriefOutcome.signale, DebriefOutcome.clique, DebriefOutcome.ignore


def adaptation():
    return charger("app.simulation_engine.adaptation")


@pytest.mark.parametrize("historique, niveau, attendu", [
    # montée
    ([S, S], 2, 3),
    ([C, S, S], 3, 4),
    ([S, S, S], 1, 2),            # une seule marche par appel
    ([IG, C, S, S], 4, 5),
    # descente
    ([C], 3, 2),
    ([S, S, C], 4, 3),
    ([S, C], 2, 1),
    # inchangé
    ([], 3, 3),
    ([S], 3, 3),
    ([C, S], 3, 3),
    ([IG], 3, 3),
    ([S, IG], 3, 3),
    ([S, S, IG], 3, 3),
    ([S, IG, S], 3, 3),
    ([C, IG], 3, 3),
    # bornes
    ([S, S], 5, 5),
    ([C], 1, 1),
    ([], 1, 1),
    ([], 5, 5),
])
def test_next_level(historique, niveau: int, attendu: int) -> None:
    a = adaptation()
    assert a.niveau_suivant(historique, niveau) == attendu
    assert a.niveau_suivant(tuple(historique), niveau) == attendu


def test_every_level_stays_within_bounds() -> None:
    a = adaptation()
    for niveau in range(1, 6):
        for historique in ([], [S, S], [C], [IG], [S]):
            assert 1 <= a.niveau_suivant(historique, niveau) <= 5


def test_function_is_pure() -> None:
    a = adaptation()
    historique = [C, S, S]
    copie = list(historique)
    assert a.niveau_suivant(historique, 2) == a.niveau_suivant(historique, 2) == 3
    assert historique == copie


@pytest.mark.parametrize("niveau", [0, 6, -1, True, False, "3", 3.0, None])
def test_invalid_level_is_refused(niveau) -> None:
    a = adaptation()
    with pytest.raises(ValueError):
        a.niveau_suivant([S, S], niveau)


@pytest.mark.parametrize("historique", [
    [S, "j'ai cliqué"],
    [S, None],
    [S, 1],
    "signale",
    None,
])
def test_invalid_history_is_refused(historique) -> None:
    a = adaptation()
    with pytest.raises(ValueError):
        a.niveau_suivant(historique, 3)


def test_nothing_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    a = adaptation()
    with caplog.at_level(logging.DEBUG):
        a.niveau_suivant([S, S], 3)
        a.niveau_suivant([C], 3)
        with pytest.raises(ValueError):
            a.niveau_suivant(["texte libre"], 3)
    assert caplog.records == []
