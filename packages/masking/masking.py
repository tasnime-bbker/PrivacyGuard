"""Masquage reversible (squelette).

Proprietaire : Membres A, B (chemin sensible — 2 approbations). Signatures et docstrings uniquement — aucune logique metier.
"""

# La table de correspondance (mapping) reste EN MEMOIRE : jamais persistee, jamais versionnee.

def tokenize(text: str) -> tuple[str, dict[str, str]]:
    """Remplace les PII par des jetons reversibles ; renvoie (texte_masque, table_de_correspondance_en_memoire).

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def detokenize(text: str, mapping: dict[str, str]) -> str:
    """Restaure les valeurs d'origine a partir de la table de correspondance fournie en memoire.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
