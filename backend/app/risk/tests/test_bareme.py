"""Tests des bandes de gravité et de la saturation du barème.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from app.contracts_models import Severity
from app.risk import vers_severity
from app.risk.bareme import BAREME_RISQUE_V1 as B


def test_bandes_aux_seuils():
    assert vers_severity(B.seuil_critical) is Severity.critical
    assert vers_severity(B.seuil_critical - 0.001) is Severity.high
    assert vers_severity(B.seuil_high) is Severity.high
    assert vers_severity(B.seuil_high - 0.001) is Severity.medium
    assert vers_severity(B.seuil_medium) is Severity.medium
    assert vers_severity(B.seuil_medium - 0.001) is Severity.low
    assert vers_severity(0.0) is Severity.low
    assert vers_severity(1.0) is Severity.critical


def test_facteur_confiance_plancher_et_plafond():
    assert B.facteur_confiance(0.0) == B.plancher_confiance     # plancher
    assert B.facteur_confiance(1.0) == 1.0                      # plafond
    assert B.plancher_confiance < B.facteur_confiance(0.5) < 1.0
    # Hors bornes : la confiance est ramenée dans [0, 1].
    assert B.facteur_confiance(-1.0) == B.plancher_confiance
    assert B.facteur_confiance(2.0) == 1.0


def test_rejete_absent_du_facteur_entite():
    # 'rejete' n'a pas de facteur : c'est le gate (le scoreur rend None).
    assert "rejete" not in B.facteur_entite
    assert B.facteur_entite["confirme"] > B.facteur_entite["a_revoir"]
