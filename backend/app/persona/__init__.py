"""Fiche persona (B4) : ce qu'un attaquant pourrait déduire des trouvailles confirmées.

Chaque attribut porte sa source, sa date et sa confiance (FR-S60). Aucune catégorie
particulière n'y entre jamais (FR-S61). Fiche chiffrée, réservée à son propriétaire,
exportable et effaçable (FR-S62, FR-S64). Vue attaquant (FR-S63) et données de
graphe (FR-S65). Contrat I-11 : `app.contracts_models.PersonaSheet`.
Propriétaire : Membre B.
"""

from .construction import (
    REGLES,
    REGLES_V1,
    REGLES_V2,
    REGLES_VERSION,
    MotifRefus,
    PersonaRefusee,
    TrouvailleDatee,
    construire_persona,
)
from .exposition import SourceExpositionPersona
from .references import reference_identifiant
from .stockage import BUT_PERSONA, AccesRefuse, Chiffreur, DepotPersona
from .vue_attaquant import PHRASES_SCENARIOS, scenarios_attaquant
from .vue_masquee import PersonaMasquee, vue_masquee

__version__ = "2.0.0"

__all__ = [
    "BUT_PERSONA",
    "PHRASES_SCENARIOS",
    "REGLES",
    "REGLES_V1",
    "REGLES_V2",
    "REGLES_VERSION",
    "AccesRefuse",
    "Chiffreur",
    "DepotPersona",
    "MotifRefus",
    "PersonaMasquee",
    "PersonaRefusee",
    "SourceExpositionPersona",
    "TrouvailleDatee",
    "construire_persona",
    "reference_identifiant",
    "scenarios_attaquant",
    "vue_masquee",
]
