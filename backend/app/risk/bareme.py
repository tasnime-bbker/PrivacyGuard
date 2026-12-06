"""Barème du score de risque (B5) — poids posés par raisonnement, documentés.

Le score est un **score borné** (produit plafonné à 1,0), **pas** une probabilité
calibrée : 0,80 ne veut pas dire « 80 % de chances ». Forme :

    score = base_catégorie × facteur_entité × facteur_confiance × (1 + Σ amplificateurs)

Le multiplicatif fait tomber la contrainte « un signalement rejeté par l'ER n'a pas
de risque » toute seule (facteur_entité absent pour `rejete` → le scoreur rend None).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.contracts_models import FindingCategory

# Seuils de bande (score borné → Severity). Valeurs de départ, à ajuster d'après
# la distribution mesurée (voir eval/).
SEUIL_CRITICAL = 0.80
SEUIL_HIGH = 0.50
SEUIL_MEDIUM = 0.25


@dataclass(frozen=True)
class BaremeRisque:
    """Poids du barème de risque, figés et documentés."""

    base_categorie: dict[FindingCategory, float]
    facteur_entite: dict[str, float]      # décision ER (valeur) → facteur ; 'rejete' absent = gate
    plancher_confiance: float             # facteur_confiance = plancher + (1-plancher)×confiance
    ampli_source_fuite: float
    ampli_page_active: float
    seuil_critical: float = SEUIL_CRITICAL
    seuil_high: float = SEUIL_HIGH
    seuil_medium: float = SEUIL_MEDIUM

    def facteur_confiance(self, confiance: float) -> float:
        """Une catégorie peu sûre tempère le score sans jamais l'annuler (plancher)."""
        borne = min(1.0, max(0.0, confiance))
        return self.plancher_confiance + (1.0 - self.plancher_confiance) * borne


# Base de sensibilité par catégorie : gravité propre, indépendante du reste.
#   leaked_password : un identifiant → prise de contrôle de compte (le plus grave)
#   identity        : identité civile, pièce d'identité
#   photo           : image d'une personne
#   contact         : téléphone/e-mail/adresse → démarchage, doxxing
#   old_account     : compte dormant, nuisance différée
#   other           : nature inconnue
_BASE = {
    FindingCategory.leaked_password: 0.85,
    FindingCategory.identity: 0.60,
    FindingCategory.photo: 0.45,
    FindingCategory.contact: 0.40,
    FindingCategory.old_account: 0.30,
    FindingCategory.other: 0.20,
}

# Facteur de la décision d'entité. 'rejete' est ABSENT à dessein : le scoreur rend
# None (contrainte 3). 'a_revoir' atténue — on n'est pas sûr que ce soit l'utilisateur.
_ENTITE = {"confirme": 1.0, "a_revoir": 0.6}

BAREME_RISQUE_V1 = BaremeRisque(
    base_categorie=_BASE,
    facteur_entite=_ENTITE,
    plancher_confiance=0.5,
    ampli_source_fuite=0.20,   # donnée sur une source de fuite / courtier de données
    ampli_page_active=0.12,    # page encore joignable → donnée exploitable maintenant
)

Bareme = BaremeRisque  # alias de lecture
