"""Tests du barème lui-même : bandes de décision, poids, invariants.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import pytest

from app.er import BAREME_V1, SEUIL_CONFIRME, SEUIL_REVOIR, DecisionEr, decider


@pytest.mark.parametrize(
    ("score", "attendu"),
    [
        (0.0, DecisionEr.rejete),
        (0.49, DecisionEr.rejete),
        (0.50, DecisionEr.a_revoir),   # borne basse incluse
        (0.84, DecisionEr.a_revoir),
        (0.85, DecisionEr.confirme),   # borne haute incluse
        (1.0, DecisionEr.confirme),
    ],
)
def test_bandes_de_decision(score, attendu) -> None:
    assert decider(score) is attendu


def test_seuils_annonces() -> None:
    assert SEUIL_CONFIRME == 0.85
    assert SEUIL_REVOIR == 0.50


def test_le_nom_pese_zero() -> None:
    # Le nom est partagé par tous les homonymes : il ne départage rien.
    nom = next(c for c in BAREME_V1 if c.nom == "name_present")
    assert nom.poids == 0.0


def test_un_identifiant_unique_seul_ne_confirme_pas() -> None:
    # e-mail ou téléphone seul : au moins « à revoir », jamais « confirmé » tout seul.
    for cible in ("email_exact", "phone_exact"):
        critere = next(c for c in BAREME_V1 if c.nom == cible)
        assert critere.poids >= SEUIL_REVOIR
        assert critere.poids < SEUIL_CONFIRME


def test_attributs_partages_seuls_ne_confirment_pas() -> None:
    # employeur/établissement/ville, même cumulés deux à deux, restent sous 0,85.
    poids = {c.nom: c.poids for c in BAREME_V1}
    assert poids["employer_exact"] + poids["school_exact"] < SEUIL_CONFIRME
    assert poids["city_exact"] < SEUIL_REVOIR


def test_noms_de_criteres_uniques() -> None:
    noms = [c.nom for c in BAREME_V1]
    assert len(noms) == len(set(noms))
