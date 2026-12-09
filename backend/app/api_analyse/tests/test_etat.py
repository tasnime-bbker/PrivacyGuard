"""Registre en mémoire des analyses, rattaché aux sessions de collecte."""

from __future__ import annotations

import threading

from ..etat import EtatAnalyse, RegistreAnalyses
from .conftest import USER


def test_creer_puis_lire_tant_que_la_session_existe() -> None:
    registre = RegistreAnalyses()
    analyse = registre.creer("s1", user_id=USER)
    assert analyse.etat is EtatAnalyse.en_cours
    assert registre.lire("s1", session_existe=lambda _: True) is analyse


def test_session_disparue_efface_l_analyse_a_la_lecture() -> None:
    registre = RegistreAnalyses()
    registre.creer("s1", user_id=USER)
    assert registre.lire("s1", session_existe=lambda _: False) is None
    assert registre.lire("s1", session_existe=lambda _: True) is None


def test_purger_ne_garde_que_les_sessions_vivantes() -> None:
    registre = RegistreAnalyses()
    registre.creer("vivante", user_id=USER)
    registre.creer("morte", user_id=USER)
    assert registre.purger(session_existe=lambda s: s == "vivante") == 1
    assert registre.lire("vivante", session_existe=lambda _: True) is not None


def test_recreer_remplace_l_analyse_precedente() -> None:
    registre = RegistreAnalyses()
    premiere = registre.creer("s1", user_id=USER)
    seconde = registre.creer("s1", user_id=USER)
    assert premiere is not seconde
    assert registre.lire("s1", session_existe=lambda _: True) is seconde


def test_progression_et_fin() -> None:
    registre = RegistreAnalyses()
    analyse = registre.creer("s1", user_id=USER)
    analyse.avancer(3, 10)
    assert (analyse.faits, analyse.total) == (3, 10)
    analyse.echouer("MASQUAGE_INDISPONIBLE")
    assert analyse.etat is EtatAnalyse.echouee
    assert analyse.erreur == "MASQUAGE_INDISPONIBLE"


def test_acces_concurrents_sans_erreur() -> None:
    registre = RegistreAnalyses()

    def travail(i: int) -> None:
        for _ in range(200):
            registre.creer(f"s{i}", user_id=USER)
            registre.purger(session_existe=lambda s: True)

    fils = [threading.Thread(target=travail, args=(i,)) for i in range(4)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert all(registre.lire(f"s{i}", session_existe=lambda _: True) for i in range(4))
