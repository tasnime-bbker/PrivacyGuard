"""Score de risque (B5) : un signalement confirmé → une gravité ordonnée et explicable.

Barème pondéré **sans modèle**, déterministe. Le nombre rendu est un **score borné**
(produit plafonné à 1,0), pas une probabilité. Un signalement rejeté par l'ER n'a pas
de risque (le scoreur rend `None`). Propriétaire : B.
"""

from .bareme import BAREME_RISQUE_V1, BaremeRisque
from .scoring import (
    FacteurRisque,
    ResultatRisque,
    scorer_risque,
    vers_severity,
)

__version__ = "0.1.0"

__all__ = [
    "BAREME_RISQUE_V1",
    "BaremeRisque",
    "FacteurRisque",
    "ResultatRisque",
    "scorer_risque",
    "vers_severity",
]
