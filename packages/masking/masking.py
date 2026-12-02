"""Masquage des PII (squelette).

Proprietaire : Membre B. Signatures et docstrings uniquement — aucune logique metier.
"""


def mask_text(text: str) -> str:
    """Masque les PII d'un texte (Presidio/spaCy).

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def build_mapping(text: str) -> dict[str, str]:
    """Construit la table de correspondance en memoire (JAMAIS persistee en clair).

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
