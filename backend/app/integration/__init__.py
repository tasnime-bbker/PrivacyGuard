"""Couche d'intégration : sorties du pipeline amont → `RawCapture` du contrat.

Comble la normalisation absente entre les agents de collecte (Apify, Facebook,
IDCrawl, recherche) et la chaîne d'analyse, **sans toucher à `contracts/`**.
"""

from .adaptateur import (
    CATEGORIES_FUITE,
    CaptureAmont,
    KindCapture,
    categorie_domaine,
    depuis_posts_apify,
    depuis_results_json,
    est_non_texte,
    statuts_profils,
)
from .dates import normaliser_date
from .provenance import (
    PROBA_NOM_SEUL_CONFIRME,
    SIGNAL_NOM_SEUL,
    contient_mot_du_nom,
    decision_par_provenance,
    mots_du_nom,
    resoudre_entite_amont,
)

__all__ = [
    "CATEGORIES_FUITE",
    "PROBA_NOM_SEUL_CONFIRME",
    "SIGNAL_NOM_SEUL",
    "CaptureAmont",
    "KindCapture",
    "categorie_domaine",
    "contient_mot_du_nom",
    "decision_par_provenance",
    "depuis_posts_apify",
    "depuis_results_json",
    "est_non_texte",
    "mots_du_nom",
    "normaliser_date",
    "resoudre_entite_amont",
    "statuts_profils",
]
