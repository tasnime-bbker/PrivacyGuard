"""Analyse de fraude d'un message suspect (B7 : FR-D05, FR-D07, FR-D08, FR-D09).

Produit le contrat I-14 `FraudVerdict` (`app.contracts_models`). Un seul appel au
modèle, par la passerelle (`app.llm_gateway`), sur un texte masqué. Voir README.md
et ADR-0010. Propriétaire : B.
"""

from .bareme import (
    BAREME_DEFAUT,
    BAREME_FRAUDE_V1,
    BAREME_FRAUDE_V1_1,
    BAREME_FRAUDE_V2,
    BAREMES,
    EXPLICATIONS,
    BaremeFraude,
    est_fraude,
)
from .exposition import AUCUNE_EXPOSITION, ExpositionFixe, SourceExposition, correler
from .linguistique import (
    CONFIG_DEFAUT,
    CONFIG_V1,
    CONFIG_V2,
    CONFIGS,
    MARQUEUR_LIEN,
    ConfigLinguistique,
    SortieLinguistique,
    SortieLinguistiqueV2,
    remplacer_liens,
)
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
    "BAREME_DEFAUT",
    "BAREME_FRAUDE_V1",
    "BAREME_FRAUDE_V1_1",
    "BAREME_FRAUDE_V2",
    "BAREMES",
    "CONFIGS",
    "CONFIG_DEFAUT",
    "CONFIG_V1",
    "CONFIG_V2",
    "EXPLICATIONS",
    "MARQUEUR_LIEN",
    "PHRASES",
    "BaremeFraude",
    "ConfigLinguistique",
    "ExpositionFixe",
    "InspecteurFixe",
    "InspecteurSafeInspect",
    "InspecteurTechnique",
    "MessageSuspect",
    "SignauxTechniques",
    "SortieLinguistique",
    "SortieLinguistiqueV2",
    "SourceExposition",
    "analyser_message",
    "correler",
    "est_fraude",
    "extraire_texte",
    "masqueur_par_defaut",
    "remplacer_liens",
    "signaux_depuis_rapport",
]
