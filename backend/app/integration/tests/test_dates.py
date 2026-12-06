"""Tests de la normalisation des trois formes de date (données inventées).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC

from app.integration import normaliser_date


def test_chaine_naive_supposee_utc() -> None:
    d = normaliser_date("2025-06-03 12:18:18")
    assert d is not None
    assert (d.year, d.month, d.day, d.hour, d.minute, d.second) == (2025, 6, 3, 12, 18, 18)
    assert d.tzinfo is not None and d.utcoffset().total_seconds() == 0  # supposée UTC


def test_chaine_iso_z() -> None:
    d = normaliser_date("2025-06-03T12:18:18Z")
    assert d is not None
    assert (d.year, d.month, d.day) == (2025, 6, 3)
    assert d.utcoffset().total_seconds() == 0


def test_objet_imbrique_timestamp_prime() -> None:
    # timestamp en millisecondes (13 chiffres) : 1700000000000 = 2023-11-14 UTC
    d = normaliser_date({"timestamp": 1700000000000, "date": "2099-01-01T00:00:00Z"})
    assert d is not None
    assert d.year == 2023  # le timestamp prime sur la chaîne


def test_objet_imbrique_repli_sur_date() -> None:
    d = normaliser_date({"timestamp": None, "date": "2022-02-02T02:02:02Z"})
    assert d is not None
    assert (d.year, d.month, d.day) == (2022, 2, 2)


def test_epoch_secondes_et_millisecondes_concordent() -> None:
    sec = normaliser_date(1700000000)       # 10 chiffres = secondes
    ms = normaliser_date(1700000000000)     # 13 chiffres = millisecondes
    assert sec is not None and ms is not None
    assert sec.year == ms.year == 2023


def test_epoch_en_chaine() -> None:
    d = normaliser_date("1700000000000")
    assert d is not None and d.year == 2023


def test_absente_rend_none_jamais_inventee() -> None:
    for valeur in (None, "", "   ", {}, {"timestamp": None, "date": None},
                   "pas une date", True, False, [], 0, -5):
        assert normaliser_date(valeur) is None


def test_date_tjs_consciente_du_fuseau() -> None:
    d = normaliser_date("2025-06-03 12:18:18")
    assert d.tzinfo is UTC or d.utcoffset().total_seconds() == 0
