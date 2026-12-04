"""Orchestration des taches asynchrones (squelette).

Proprietaire : Membre A. Signatures et docstrings uniquement — aucune logique metier.
"""


def enqueue(name: str, payload: dict[str, object]) -> str:
    """Place une tache (Celery/Redis) et renvoie son identifiant.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
