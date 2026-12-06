"""Generation de courriers (squelette).

Proprietaire : Membre C. Signatures et docstrings uniquement — aucune logique metier.
"""


def draft_letter(kind: str, context: dict[str, object]) -> str:
    """Redige un courrier (reclamation, demande d'effacement RGPD) a partir d'un gabarit.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
