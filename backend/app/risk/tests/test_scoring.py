"""Tests du score de risque : gate ER, monotonie, amplificateurs, atténuations.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from app.contracts_models import FindingCategory, Severity
from app.risk import scorer_risque


def test_er_rejete_aucun_risque(er_rejete):
    # Contrainte 3 : un signalement rejeté par l'ER n'a pas de risque.
    assert scorer_risque(FindingCategory.leaked_password, 1.0, er_rejete) is None


def test_mot_de_passe_confirme_sur_fuite_est_critical(er_confirme):
    r = scorer_risque(FindingCategory.leaked_password, 1.0, er_confirme,
                      source_fuite=True, page_active=True)
    assert r is not None
    assert r.severity is Severity.critical
    noms = {f.nom for f in r.facteurs}
    assert {"sensibilite", "entite", "source_fuite", "page_active"} <= noms


def test_monotonie_par_categorie(er_confirme):
    # À entité et amplificateurs égaux, la gravité suit l'ordre de sensibilité.
    scores = {
        cat: scorer_risque(cat, 1.0, er_confirme).score
        for cat in (FindingCategory.leaked_password, FindingCategory.identity,
                    FindingCategory.photo, FindingCategory.contact,
                    FindingCategory.old_account, FindingCategory.other)
    }
    ordonnes = list(scores.values())
    assert ordonnes == sorted(ordonnes, reverse=True)
    assert scores[FindingCategory.leaked_password] > scores[FindingCategory.other]


def test_confirme_surclasse_a_revoir(er_confirme, er_a_revoir):
    # À catégorie égale, « confirmé » doit toujours scorer plus haut qu'« à revoir ».
    for cat in FindingCategory:
        haut = scorer_risque(cat, 1.0, er_confirme).score
        bas = scorer_risque(cat, 1.0, er_a_revoir).score
        assert haut > bas


def test_amplificateur_source_fuite_augmente(er_confirme):
    sans = scorer_risque(FindingCategory.contact, 1.0, er_confirme, source_fuite=False).score
    avec = scorer_risque(FindingCategory.contact, 1.0, er_confirme, source_fuite=True).score
    assert avec > sans


def test_confiance_basse_tempere_sans_annuler(er_confirme):
    sur = scorer_risque(FindingCategory.identity, 1.0, er_confirme).score
    incertain = scorer_risque(FindingCategory.identity, 0.0, er_confirme).score
    assert 0.0 < incertain < sur       # tempéré, jamais nul


def test_score_borne_a_un(er_confirme):
    r = scorer_risque(FindingCategory.leaked_password, 1.0, er_confirme,
                      source_fuite=True, page_active=True)
    assert 0.0 <= r.score <= 1.0
