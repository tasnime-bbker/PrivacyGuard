"""Difficulté adaptative (FR-P10, bonus) : fonction pure, sans état ni journal.

Règle, appliquée à la fin de l'historique des issues (du plus ancien au plus récent) :
- un « clique » en dernier → niveau − 1 ;
- deux « signale » consécutifs en dernier → niveau + 1 (une seule marche par appel) ;
- sinon le niveau est inchangé.
Le résultat reste entre 1 et 5. Aucune conversion de type : seuls des
`DebriefOutcome` et un niveau entier de 1 à 5 sont acceptés (`ValueError` sinon).

Limite : le lien avec le profil du Tutor n'est pas fait ; l'appelant fournit
l'historique et le niveau courant.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.contracts_models.simulation import DebriefOutcome

NIVEAU_MIN = 1
NIVEAU_MAX = 5


def niveau_suivant(historique: Sequence[DebriefOutcome], niveau_actuel: int) -> int:
    """Niveau de la prochaine simulation selon les dernières issues."""
    if (not isinstance(niveau_actuel, int) or isinstance(niveau_actuel, bool)
            or not NIVEAU_MIN <= niveau_actuel <= NIVEAU_MAX):
        raise ValueError("niveau hors de 1 à 5")
    if (not isinstance(historique, Sequence) or isinstance(historique, str | bytes)
            or any(not isinstance(h, DebriefOutcome) for h in historique)):
        raise ValueError("historique : suite d'issues DebriefOutcome attendue")

    fin = tuple(historique[-2:])
    if fin[-1:] == (DebriefOutcome.clique,):
        niveau = niveau_actuel - 1
    elif fin == (DebriefOutcome.signale, DebriefOutcome.signale):
        niveau = niveau_actuel + 1
    else:
        niveau = niveau_actuel
    return max(NIVEAU_MIN, min(NIVEAU_MAX, niveau))
