"""Classification des signalements (chantier B2). Propriétaire : B.

Un `MaskedDocument` -> une catégorie `FindingCategory` + un score de confiance,
par un seul appel au modèle via `app.llm_gateway`.
"""

from .classification import (
    DELAI_CLASSIFICATION_S,
    GABARIT,
    Interrogateur,
    ResultatClassification,
    SortieModele,
    classifier_signalement,
)

__all__ = [
    "DELAI_CLASSIFICATION_S",
    "GABARIT",
    "Interrogateur",
    "ResultatClassification",
    "SortieModele",
    "classifier_signalement",
]
