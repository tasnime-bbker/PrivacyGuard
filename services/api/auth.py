"""Authentification (squelette).

Proprietaire : Membre A. Signatures et docstrings uniquement — aucune logique metier.
"""


def register_user(email: str, password: str) -> str:
    """Cree un compte et renvoie son identifiant.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def authenticate(email: str, password: str) -> str:
    """Verifie les identifiants et renvoie un jeton.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
