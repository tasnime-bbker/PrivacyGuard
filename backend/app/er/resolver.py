"""Résolution d'entité : décider si un signalement concerne l'utilisateur déclaré.

Barème **explicite** (voir `bareme.py`), **sans aucun modèle** : la décision doit être
explicable (« confirmé parce que l'e-mail correspond et que l'établissement est celui
déclaré ») et reproductible, car elle déclenche des actions irréversibles côté
utilisateur (ADR-0007).

Le score rendu est un SCORE BORNÉ (somme de poids plafonnée à 1,0), **pas** une
probabilité calibrée — bien que le contrat `ErScore` nomme le champ `probability`.

DISCIPLINE PII : ce module lit le texte **en clair** (comparer un e-mail exige
l'e-mail). Il obéit donc à la même règle que le masquage — **aucune valeur en clair**
dans les journaux ni dans les explications rendues à l'interface. Les journaux ne
portent que l'identifiant de capture, la décision et les **noms** des critères ; les
explications sont des phrases figées du barème.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from app.contracts_models import ErScore, RawCapture

from .bareme import BAREME_V1, SEUIL_CONFIRME, SEUIL_REVOIR, Bareme
from .normalisation import (
    contient_email,
    contient_handle,
    contient_mot,
    telephones_presents,
)
from .profil import ProfilUtilisateur

_journal = logging.getLogger("er")


class DecisionEr(StrEnum):
    """Bande de décision issue du score borné."""

    confirme = "confirme"      # score >= 0,85 : même personne, confirmé automatiquement
    a_revoir = "a_revoir"      # 0,50 <= score < 0,85 : soumis à l'utilisateur
    rejete = "rejete"          # score < 0,50 : homonyme rejeté


@dataclass(frozen=True)
class ContributionCritere:
    """Un critère et son apport à la décision — pour que l'interface explique.

    `explication` est une phrase figée du barème, **sans valeur en clair**.
    """

    critere: str
    poids: float
    present: bool
    explication: str


@dataclass(frozen=True)
class ResultatEr:
    """Résultat complet d'une résolution d'entité."""

    er: ErScore                              # contrat (probability + signals), stockable dans Finding
    decision: DecisionEr
    contributions: tuple[ContributionCritere, ...]   # tous les critères, présents ou non


# Observation de chaque genre de critère sur le texte en clair. Rend un booléen :
# le critère est-il présent ? Aucune valeur n'en sort — seulement présent/absent.
_OBSERVATEURS: dict[str, Callable[[str, ProfilUtilisateur], bool]] = {
    "email": lambda texte, profil: any(contient_email(texte, v) for v in profil.emails),
    "phone": lambda texte, profil: bool(profil.phones & telephones_presents(texte)),
    "address": lambda texte, profil: any(contient_mot(texte, v) for v in profil.addresses),
    "handle": lambda texte, profil: any(contient_handle(texte, v) for v in profil.handles),
    "employer": lambda texte, profil: any(contient_mot(texte, v) for v in profil.employers),
    "school": lambda texte, profil: any(contient_mot(texte, v) for v in profil.schools),
    "city": lambda texte, profil: any(contient_mot(texte, v) for v in profil.cities),
    "name": lambda texte, profil: any(contient_mot(texte, v) for v in profil.names),
}


def decider(score: float) -> DecisionEr:
    """Classe un score borné dans une bande : confirmé (≥ 0,85), à revoir (≥ 0,50), rejeté."""
    if score >= SEUIL_CONFIRME:
        return DecisionEr.confirme
    if score >= SEUIL_REVOIR:
        return DecisionEr.a_revoir
    return DecisionEr.rejete


def resoudre_entite(
    capture: RawCapture,
    profil: ProfilUtilisateur,
    *,
    bareme: Bareme = BAREME_V1,
) -> ResultatEr:
    """Décide si `capture` concerne `profil`, par somme pondérée des critères observés.

    Rend le score borné, la bande de décision, et la liste de TOUS les critères (présents
    ou non) avec une explication sans valeur en clair, pour l'interface. Un critère
    « présent » ajoute son poids ; le total est plafonné à 1,0.
    """
    texte = f"{capture.title}\n{capture.raw_text}"
    contributions: list[ContributionCritere] = []
    signals: dict[str, float] = {}
    total = 0.0
    for critere in bareme:
        present = _OBSERVATEURS[critere.genre](texte, profil)
        contributions.append(
            ContributionCritere(
                critere=critere.nom,
                poids=critere.poids,
                present=present,
                explication=(
                    critere.explication_presente if present else critere.explication_absente
                ),
            )
        )
        if present:
            signals[critere.nom] = critere.poids
            total += critere.poids

    score = min(1.0, round(total, 4))
    decision = decider(score)

    # Journal SANS PII : identifiant de capture, décision, et noms des critères présents.
    _journal.info(
        "ER capture=%s decision=%s score=%.2f criteres_presents=%s",
        capture.id,
        decision.value,
        score,
        [c.critere for c in contributions if c.present],
    )

    return ResultatEr(
        er=ErScore(probability=score, signals=signals),
        decision=decision,
        contributions=tuple(contributions),
    )
