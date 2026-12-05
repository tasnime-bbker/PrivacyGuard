"""Résolution d'entité (chantier B3). Propriétaire : Membre B.

Décide, par un **barème pondéré explicite** (sans aucun modèle), si un signalement
concerne l'utilisateur déclaré ou un homonyme du même nom. Le résultat porte un SCORE
BORNÉ (somme de poids plafonnée à 1,0, **pas** une probabilité calibrée) et la liste
des critères ayant contribué, pour que l'interface explique sa décision. Bandes :
confirmé ≥ 0,85 ; à revoir ≥ 0,50 ; sinon rejeté. Voir ADR-0007 et le README du module.
"""

from .bareme import BAREME_V1, SEUIL_CONFIRME, SEUIL_REVOIR, Bareme, Critere
from .decisions import (
    JournalDecisions,
    JournalDecisionsFichier,
    JournalDecisionsMemoire,
    ReponseUtilisateur,
    deja_tranche,
)
from .profil import ProfilUtilisateur
from .resolver import (
    ContributionCritere,
    DecisionEr,
    ResultatEr,
    decider,
    resoudre_entite,
)

__all__ = [
    "BAREME_V1",
    "SEUIL_CONFIRME",
    "SEUIL_REVOIR",
    "Bareme",
    "Critere",
    "ContributionCritere",
    "DecisionEr",
    "ResultatEr",
    "ProfilUtilisateur",
    "ReponseUtilisateur",
    "JournalDecisions",
    "JournalDecisionsFichier",
    "JournalDecisionsMemoire",
    "decider",
    "deja_tranche",
    "resoudre_entite",
]
