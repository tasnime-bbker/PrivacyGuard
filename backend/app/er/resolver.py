"""Resolution d'entites (squelette).

Proprietaire : Membre B. Signatures et docstrings uniquement — aucune logique metier.
"""

THRESHOLD_MATCH = 0.85  # >= : meme personne
THRESHOLD_REVIEW = 0.50  # >= : a verifier ; sinon : homonyme rejete

def match_probability(user_profile: dict[str, object], finding: dict[str, object]) -> float:
    """Renvoie la probabilite (0..1) qu'une trouvaille concerne l'utilisateur verifie.

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError


def decide(probability: float) -> str:
    """Decide 'match' (>= 0,85), 'review' (>= 0,50) ou 'reject' (< 0,50).

    Critere d'acceptation : voir l'exigence FR-xxx liee a ce module.
    """
    raise NotImplementedError
