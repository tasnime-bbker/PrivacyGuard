"""Analyse de fraude d'un message suspect (B7 : FR-D05, FR-D07, FR-D08, FR-D09).

Produit le contrat I-14 `FraudVerdict` (`app.contracts_models`). Un seul appel au
modèle, par la passerelle (`app.llm_gateway`), sur un texte masqué. Voir README.md
et ADR-0010. Propriétaire : B.
"""

from .bareme import BAREME_FRAUDE_V1, BAREMES, EXPLICATIONS, BaremeFraude, est_fraude
from .exposition import AUCUNE_EXPOSITION, ExpositionFixe, SourceExposition, correler
from .linguistique import MARQUEUR_LIEN, SortieLinguistique, remplacer_liens
from .moteur import MessageSuspect, analyser_message, extraire_texte, masqueur_par_defaut
from .recommandations import PHRASES
from .technique import (
    InspecteurFixe,
    InspecteurSafeInspect,
    InspecteurTechnique,
    SignauxTechniques,
    signaux_depuis_rapport,
)

__all__ = [
    "AUCUNE_EXPOSITION",
    "BAREME_FRAUDE_V1",
    "BAREMES",
    "EXPLICATIONS",
    "MARQUEUR_LIEN",
    "PHRASES",
    "BaremeFraude",
    "ExpositionFixe",
    "InspecteurFixe",
    "InspecteurSafeInspect",
    "InspecteurTechnique",
    "MessageSuspect",
    "SignauxTechniques",
    "SortieLinguistique",
    "SourceExposition",
    "analyser_message",
    "correler",
    "est_fraude",
    "extraire_texte",
    "masqueur_par_defaut",
    "remplacer_liens",
    "signaux_depuis_rapport",
]
