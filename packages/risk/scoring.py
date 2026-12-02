"""Scoring de risque (squelette).

Proprietaire : Membre B. Signatures et docstrings uniquement — aucune logique metier.
"""


def reidentification_risk(features: dict[str, object]) -> float:
    """Estime le risque de re-identification d'un profil.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
