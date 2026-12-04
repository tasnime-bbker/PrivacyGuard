"""Gestion du consentement (squelette).

Proprietaire : Membre A. Signatures et docstrings uniquement — aucune logique metier.
"""


def grant_consent(user_id: str, scope: str) -> None:
    """Enregistre un consentement explicite et horodate.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def revoke_consent(user_id: str, scope: str) -> None:
    """Revoque un consentement existant.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
