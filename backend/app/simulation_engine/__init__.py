"""Moteur de simulation d'hameçonnage (B6, module 2) : FR-P04 à FR-P07, FR-P09, FR-P10.

Produit des messages d'entraînement à partir de la persona MASQUÉE, sans jamais
voir une valeur réelle : organismes fictifs, domaines en `.test`, marqueur
technique et bandeau visible sur chaque message, aucune saisie collectée. La
livraison, le consentement et les événements relèvent de C ; le remplacement des
jetons se fait à l'envoi par `assembler` (appelé par A ou C).

Le modèle (via `app.llm_gateway`) ne rédige que l'objet et une accroche bornés ;
tout échec donne le message du gabarit avec un motif de repli codé
(`generer_message`). Le débrief (`construire_debrief`) et la difficulté adaptative
(`niveau_suivant`) n'utilisent que des codes, sans modèle.
"""

from .adaptation import niveau_suivant
from .assemblage import AssemblageRefuse, MessageAssemble, MotifAssemblage, assembler
from .controles import controler_message
from .debrief import VERSION_DEBRIEF, construire_debrief, recommandations
from .gabarits import EMPREINTES_GABARITS, VERSION_GABARITS, charger_gabarits
from .generation import (
    CLES_PROMPT,
    MOTIFS_REJET,
    VERSION_MOTIFS_SECRET,
    SortieModele,
    demande_secret,
    generer_message,
    motif_rejet_champs,
)
from .marques import EMPREINTE_MARQUES, VERSION_MARQUES, controler_domaine, controler_texte
from .moteur import GabaritNonConforme, generer_depuis_gabarit
from .selection import scores_depuis_evaluation, selectionner

__all__ = [
    "CLES_PROMPT",
    "EMPREINTES_GABARITS",
    "EMPREINTE_MARQUES",
    "MOTIFS_REJET",
    "VERSION_DEBRIEF",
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
    "construire_debrief",
    "controler_domaine",
    "controler_message",
    "controler_texte",
    "demande_secret",
    "generer_depuis_gabarit",
    "generer_message",
    "motif_rejet_champs",
    "niveau_suivant",
    "recommandations",
    "scores_depuis_evaluation",
    "selectionner",
]
