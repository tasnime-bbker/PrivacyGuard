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
from .provenance import decision_par_provenance, resoudre_entite_amont

__all__ = [
    "CATEGORIES_FUITE",
    "CaptureAmont",
    "KindCapture",
    "categorie_domaine",
    "decision_par_provenance",
    "depuis_posts_apify",
    "depuis_results_json",
    "est_non_texte",
    "normaliser_date",
    "resoudre_entite_amont",
    "statuts_profils",
]
