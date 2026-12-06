"""Score de risque (B5) : transforme un signalement confirmé en gravité ordonnée.

Déterministe, explicable, **sans modèle** — mêmes principes que l'ER (B3). Rend le
score borné, la `Severity` du contrat, et la **liste des facteurs** ayant contribué,
pour une justification en une phrase. Un signalement **rejeté par l'ER n'a pas de
risque** : le scoreur rend `None` (contrainte 3).

Discipline PII : le scoreur ne reçoit jamais le texte en clair (seulement catégorie,
confiance, décision ER et deux booléens) ; ses explications sont des phrases figées.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.contracts_models import FindingCategory, Severity
from app.er import DecisionEr, ResultatEr

from .bareme import BAREME_RISQUE_V1, BaremeRisque

_journal = logging.getLogger("app.risk")

# Phrases figées pour l'interface, SANS aucune donnée personnelle.
_EXPL_CATEGORIE = {
    FindingCategory.leaked_password: "un mot de passe est exposé",
    FindingCategory.identity: "une identité civile est exposée",
    FindingCategory.photo: "une photo de la personne est exposée",
    FindingCategory.contact: "une coordonnée est exposée",
    FindingCategory.old_account: "un ancien compte est exposé",
    FindingCategory.other: "une donnée de nature indéterminée est exposée",
}
_EXPL_ENTITE = {
    "confirme": "l'identité est confirmée",
    "a_revoir": "l'identité reste à confirmer",
}
_EXPL_SOURCE_FUITE = "la donnée est sur une source de fuite ou un courtier de données"
_EXPL_PAGE_ACTIVE = "la page est encore accessible"
_EXPL_CONFIANCE = "la catégorie est incertaine"


@dataclass(frozen=True)
class FacteurRisque:
    """Un facteur ayant contribué au score, pour l'explication (sans PII)."""

    nom: str            # sensibilite | entite | confiance | source_fuite | page_active
    genre: str          # base | entite | confiance | amplificateur
    valeur: float       # sa contribution (facteur ou surcote)
    explication: str    # phrase figée


@dataclass(frozen=True)
class ResultatRisque:
    """Résultat du score de risque : gravité du contrat + score borné + facteurs."""

    severity: Severity
    score: float                           # score borné 0..1, PAS une probabilité
    facteurs: tuple[FacteurRisque, ...]


def vers_severity(score: float, bareme: BaremeRisque = BAREME_RISQUE_V1) -> Severity:
    """Traduit un score borné en valeur de l'énumération `Severity` du contrat."""
    if score >= bareme.seuil_critical:
        return Severity.critical
    if score >= bareme.seuil_high:
        return Severity.high
    if score >= bareme.seuil_medium:
        return Severity.medium
    return Severity.low


def scorer_risque(
    categorie: FindingCategory,
    confiance: float,
    resultat_er: ResultatEr,
    *,
    source_fuite: bool = False,
    page_active: bool = False,
    bareme: BaremeRisque = BAREME_RISQUE_V1,
) -> ResultatRisque | None:
    """Score de risque d'un signalement, ou `None` si l'ER l'a rejeté.

    `source_fuite` et `page_active` sont les amplificateurs, calculés en amont
    (le premier depuis la catégorie de domaine, le second depuis mode/`http_status`).
    """
    decision = resultat_er.decision
    if decision is DecisionEr.rejete:
        # Contrainte 3 : ce ne sont pas les données de l'utilisateur → aucun risque.
        _journal.info("risque: capture rejetée par l'ER, aucun score calculé")
        return None

    facteur_entite = bareme.facteur_entite.get(decision.value, 0.0)
    base = bareme.base_categorie.get(categorie, bareme.base_categorie[FindingCategory.other])
    facteur_conf = bareme.facteur_confiance(confiance)

    facteurs = [
        FacteurRisque("sensibilite", "base", base,
                      _EXPL_CATEGORIE.get(categorie, _EXPL_CATEGORIE[FindingCategory.other])),
        FacteurRisque("entite", "entite", facteur_entite, _EXPL_ENTITE[decision.value]),
    ]
    if facteur_conf < 1.0:
        facteurs.append(FacteurRisque("confiance", "confiance", facteur_conf, _EXPL_CONFIANCE))

    somme_ampli = 0.0
    if source_fuite:
        somme_ampli += bareme.ampli_source_fuite
        facteurs.append(FacteurRisque("source_fuite", "amplificateur",
                                      bareme.ampli_source_fuite, _EXPL_SOURCE_FUITE))
    if page_active:
        somme_ampli += bareme.ampli_page_active
        facteurs.append(FacteurRisque("page_active", "amplificateur",
                                      bareme.ampli_page_active, _EXPL_PAGE_ACTIVE))

    score = min(1.0, round(base * facteur_entite * facteur_conf * (1.0 + somme_ampli), 4))
    return ResultatRisque(severity=vers_severity(score, bareme), score=score,
                          facteurs=tuple(facteurs))
