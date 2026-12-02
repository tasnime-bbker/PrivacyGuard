"""Connecteurs de sources (squelette).

Proprietaire : Membre A. Signatures et docstrings uniquement — aucune logique metier.
"""


def fetch(connector: str, target: str) -> bytes:
    """Recupere le contenu brut d'une source externe.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
