"""Accès en lecture aux sessions de collecte de A (sans modifier le code de A)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.auth import principal
from app.services.scan_archive import LOCAL_USER
from app.services.session_store import session_store

from ..sessions_a import AccesSessionsA

COMPTE = "00000000-0000-0000-0000-00000000c001"


@pytest.fixture
def session_locale():
    session_store._sessions["s-test-locale"] = {"identity": {"name": "X"}, "tasks": {}}
    yield "s-test-locale"
    session_store.clear("s-test-locale")


@pytest.fixture
def session_d_un_compte():
    session_store._sessions["s-test-compte"] = {"identity": {}, "owner_id": COMPTE}
    yield "s-test-compte"
    session_store.clear("s-test-compte")


class _Tache:
    def __init__(self, finie: bool) -> None:
        self._finie = finie

    def done(self) -> bool:
        return self._finie


def test_session_locale_lisible_hors_connexion(session_locale) -> None:
    acces = AccesSessionsA()
    session = acces.session(session_locale)
    assert session is not None
    assert acces.proprietaire(session) == LOCAL_USER
    assert acces.existe(session_locale)


def test_session_d_un_compte_reservee_a_ce_compte(session_d_un_compte) -> None:
    acces = AccesSessionsA()
    assert acces.session(session_d_un_compte) is None
    jeton = principal.set(SimpleNamespace(id=COMPTE, age_verified=True))
    try:
        session = acces.session(session_d_un_compte)
        assert session is not None
        assert acces.proprietaire(session) == COMPTE
    finally:
        principal.reset(jeton)


def test_session_inconnue() -> None:
    acces = AccesSessionsA()
    assert acces.session("inconnue") is None
    assert acces.existe("inconnue") is False


def test_collecte_en_cours_selon_les_taches(session_locale) -> None:
    acces = AccesSessionsA()
    session = acces.session(session_locale)
    assert acces.collecte_en_cours(session) is False
    session["tasks"] = {"platforms": _Tache(False)}
    assert acces.collecte_en_cours(session) is True
    session["tasks"] = {"platforms": _Tache(True)}
    assert acces.collecte_en_cours(session) is False
