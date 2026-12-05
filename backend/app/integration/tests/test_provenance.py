"""Tests de la décision d'entité par provenance (les deux chemins).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import pytest

from app.contracts_models import ErScore
from app.er import DecisionEr, ProfilUtilisateur, ResultatEr
from app.integration import KindCapture, decision_par_provenance, resoudre_entite_amont

_PROFIL = ProfilUtilisateur(user_id="amont")


def _barème_interdit(capture, profil):
    raise AssertionError("le barème ne doit pas être appelé pour du contenu")


# --- Chemin DÉCOUVERTE : le barème s'applique, inchangé ----------------------
def test_discovery_delegue_au_bareme(faire_amont):
    marqueur = ResultatEr(er=ErScore(probability=0.42, signals={}),
                          decision=DecisionEr.rejete, contributions=())
    appels = []

    def faux_resolveur(capture, profil):
        appels.append(capture.id)
        return marqueur

    amont = faire_amont(KindCapture.discovery)
    resultat = resoudre_entite_amont(amont, _PROFIL, resolveur=faux_resolveur)
    assert resultat is marqueur          # décision = sortie du barème, telle quelle
    assert appels == ["t1"]              # le barème a bien été appelé


# --- Chemin CONTENU : décision par provenance, sans barème -------------------
def test_content_profil_confirme_donne_confirme(faire_amont):
    amont = faire_amont(KindCapture.content, provenance_statut="confirmed")
    resultat = resoudre_entite_amont(amont, _PROFIL, resolveur=_barème_interdit)
    assert resultat.decision is DecisionEr.confirme
    assert resultat.er.signals == {"provenance": 1.0}     # score marqué provenance, pas barème


def test_content_profil_en_attente_donne_a_revoir(faire_amont):
    amont = faire_amont(KindCapture.content, provenance_statut="needs_confirmation")
    resultat = resoudre_entite_amont(amont, _PROFIL, resolveur=_barème_interdit)
    assert resultat.decision is DecisionEr.a_revoir


@pytest.mark.parametrize("statut", [None, "", "unknown", "pending"])
def test_content_jamais_confirme_par_defaut(faire_amont, statut):
    amont = faire_amont(KindCapture.content, provenance_statut=statut)
    resultat = resoudre_entite_amont(amont, _PROFIL, resolveur=_barème_interdit)
    assert resultat.decision is DecisionEr.a_revoir       # jamais confirme sans statut explicite


def test_decision_par_provenance_unitaire():
    assert decision_par_provenance("confirmed") is DecisionEr.confirme
    for statut in (None, "", "needs_confirmation", "autre"):
        assert decision_par_provenance(statut) is DecisionEr.a_revoir
