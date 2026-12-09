"""Risque (B5) : gravité d'une trouvaille et score d'exposition d'un utilisateur.

Gravité : un signalement confirmé → une gravité ordonnée et explicable.

Barème pondéré **sans modèle**, déterministe. Le nombre rendu est un **score borné**
(produit plafonné à 1,0), pas une probabilité. Un signalement rejeté par l'ER n'a pas
de risque (le scoreur rend `None`). Propriétaire : B.
"""

from .bareme import BAREME_RISQUE_V1, BaremeRisque
from .bareme_exposition import BAREME_EXPOSITION_V1, BaremeExposition
from .exposition import (
    EntreeRisque,
    evaluer_risque,
    simuler_action,
    simuler_actions,
    types_depuis_persona,
)
from .historique import (
    BUT_RISQUE,
    ComparaisonRisque,
    DepotRisque,
    EcartScenario,
    RapportMensuel,
    comparer,
    construire_rapport_mensuel,
)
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
    # Score d'exposition (FR-S70 à FR-S74)
    "BAREME_EXPOSITION_V1",
    "BUT_RISQUE",
    "BaremeExposition",
    "ComparaisonRisque",
    "DepotRisque",
    "EcartScenario",
    "EntreeRisque",
    "RapportMensuel",
    "comparer",
    "construire_rapport_mensuel",
    "evaluer_risque",
    "simuler_action",
    "simuler_actions",
    "types_depuis_persona",
]
