"""Controleur de politique (squelette).

Proprietaire : Membre A. Signatures et docstrings uniquement — aucune logique metier.
"""


def verify_ownership(user_id: str, identifier: str) -> bool:
    """Verifie qu'un identifiant appartient bien a l'utilisateur verifie.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def authorize(user_id: str, action: str, domain: str) -> bool:
    """Autorise une action selon les listes blanches d'actions et de domaines ; bloque tout ce qui sort du perimetre.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def check_rate_limit(user_id: str, action: str) -> bool:
    """Applique la limitation de debit par utilisateur et par action.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
