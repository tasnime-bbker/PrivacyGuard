"""Service de detection de fraude (squelette).

Proprietaire : Membre B. Signatures et docstrings uniquement — aucune logique metier.
"""


def score_fraud(signals: dict[str, object]) -> float:
    """Renvoie un score de risque de fraude pour des signaux donnes.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
