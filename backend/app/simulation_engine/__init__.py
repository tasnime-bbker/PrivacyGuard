"""Moteur de simulation d'hameçonnage (B6, module 2) : FR-P04 à FR-P07, FR-P09.

Produit des messages d'entraînement à partir de la persona MASQUÉE, sans jamais
voir une valeur réelle : organismes fictifs, domaines en `.test`, marqueur
technique et bandeau visible sur chaque message, aucune saisie collectée. La
livraison, le consentement et les événements relèvent de C ; le remplacement des
jetons se fait à l'envoi par `assembler` (appelé par A ou C).

Le modèle (via `app.llm_gateway`) ne rédige que l'objet et une accroche bornés ;
tout échec donne le message du gabarit avec un motif de repli codé
(`generer_message`).
"""

from .assemblage import AssemblageRefuse, MessageAssemble, MotifAssemblage, assembler
from .controles import controler_message
from .gabarits import EMPREINTES_GABARITS, VERSION_GABARITS, charger_gabarits
from .generation import (
    CLES_PROMPT,
    VERSION_MOTIFS_SECRET,
    SortieModele,
    demande_secret,
    generer_message,
)
from .marques import EMPREINTE_MARQUES, VERSION_MARQUES, controler_domaine, controler_texte
from .moteur import GabaritNonConforme, generer_depuis_gabarit
from .selection import scores_depuis_evaluation, selectionner

__all__ = [
    "CLES_PROMPT",
    "EMPREINTES_GABARITS",
    "EMPREINTE_MARQUES",
    "VERSION_GABARITS",
    "VERSION_MARQUES",
    "VERSION_MOTIFS_SECRET",
    "AssemblageRefuse",
    "GabaritNonConforme",
    "MessageAssemble",
    "MotifAssemblage",
    "SortieModele",
    "assembler",
    "charger_gabarits",
    "controler_domaine",
    "controler_message",
    "controler_texte",
    "demande_secret",
    "generer_depuis_gabarit",
    "generer_message",
    "scores_depuis_evaluation",
    "selectionner",
]
