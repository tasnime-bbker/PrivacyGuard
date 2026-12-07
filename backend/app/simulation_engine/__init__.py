"""Moteur de simulation d'hameçonnage (B6, module 2) : FR-P04 à FR-P07, FR-P09.

Produit des messages d'entraînement à partir de la persona MASQUÉE, sans jamais
voir une valeur réelle : organismes fictifs, domaines en `.test`, marqueur
technique et bandeau visible sur chaque message, aucune saisie collectée. La
livraison, le consentement et les événements relèvent de C ; le remplacement des
jetons se fait à l'envoi par `assembler` (appelé par A ou C).

Phase 1 : gabarits seuls, aucun appel au modèle.
"""

from .assemblage import AssemblageRefuse, MessageAssemble, MotifAssemblage, assembler
from .controles import controler_message
from .gabarits import EMPREINTES_GABARITS, VERSION_GABARITS, charger_gabarits
from .marques import EMPREINTE_MARQUES, VERSION_MARQUES, controler_domaine, controler_texte
from .moteur import GabaritNonConforme, generer_depuis_gabarit
from .selection import scores_depuis_evaluation, selectionner

__all__ = [
    "EMPREINTES_GABARITS",
    "EMPREINTE_MARQUES",
    "VERSION_GABARITS",
    "VERSION_MARQUES",
    "AssemblageRefuse",
    "GabaritNonConforme",
    "MessageAssemble",
    "MotifAssemblage",
    "assembler",
    "charger_gabarits",
    "controler_domaine",
    "controler_message",
    "controler_texte",
    "generer_depuis_gabarit",
    "scores_depuis_evaluation",
    "selectionner",
]
