"""Connecteurs reseaux sociaux (squelette).

Proprietaire : Membre A. Signatures et docstrings uniquement — aucune logique metier.
"""


def fetch(connector: str, target: str) -> list[dict[str, object]]:
    """Collecte cote reseaux sociaux via un connecteur, en respectant les delais et sans contournement.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
