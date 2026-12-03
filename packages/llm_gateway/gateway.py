"""Passerelle LLM (squelette).

Proprietaire : Membres A, B (chemin sensible — 2 approbations). Signatures et docstrings uniquement — aucune logique metier.
"""

# Modele local par defaut (voir docs/adr/0002). L'entree DOIT etre deja masquee.
DEFAULT_MODEL = "qwen2.5:7b"

def generate(masked_prompt: str, schema: dict[str, object], model: str = DEFAULT_MODEL) -> dict[str, object]:
    """Appelle le LLM LOCAL sur une entree deja masquee, sans aucun outil, et renvoie une sortie validee par schema JSON strict.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def validate_output(raw: str, schema: dict[str, object]) -> dict[str, object]:
    """Valide la sortie brute du modele contre un schema JSON strict ; rejette toute sortie non conforme.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
