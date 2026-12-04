"""Score d'exposition (squelette).

Proprietaire : Membre B. Signatures et docstrings uniquement — aucune logique metier.
"""


def exposure_score(persona: dict[str, object]) -> dict[str, object]:
    """Calcule le score global (0..100) et par scenario (sensibilite x visibilite x fraicheur x confiance ER x exploitabilite, avec saturation) et renvoie l'explication de chaque facteur.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
