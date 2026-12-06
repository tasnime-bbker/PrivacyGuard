"""Tests de la classification — le modèle n'est JAMAIS appelé.

On injecte un faux `interroger` (point d'injection de `classifier_signalement`).
On couvre : réponse conforme, sortie non conforme au schéma, catégorie inconnue,
délai dépassé. La qualité du modèle se mesure dans `eval/`, pas ici.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from app.classification import (
    DELAI_CLASSIFICATION_S,
    ResultatClassification,
    SortieModele,
    classifier_signalement,
)
from app.contracts_models import FindingCategory, MaskedDocument
from app.llm_gateway import DelaiDepasse, ErreurReseau, ModeleIndisponible, SortieNonConforme

# Texte DÉJÀ masqué (jetons à la place des PII) : le contrat MaskedDocument refuse
# toute donnée en clair, donc aucun e-mail/téléphone littéral ici.
DOCUMENT = MaskedDocument(
    text="Ancien compte au nom de [PERSON_1] retrouvé sur un forum oublié.",
    tokens=["[PERSON_1]"],
    source_capture_id="cap_0001",
    lang="fr",
)


class _FauxInterrogateur:
    """Faux client : enregistre les appels, renvoie une sortie figée ou lève une erreur."""

    def __init__(self, *, renvoie: BaseModel | None = None, leve: Exception | None = None) -> None:
        self._renvoie = renvoie
        self._leve = leve
        self.appels: list[dict] = []

    def __call__(self, prompt, schema, *, systeme=None, modele="", delai_s=0.0, reprise=True):
        self.appels.append({
            "prompt": prompt, "schema": schema, "systeme": systeme,
            "modele": modele, "delai_s": delai_s, "reprise": reprise,
        })
        if self._leve is not None:
            raise self._leve
        assert self._renvoie is not None
        return self._renvoie


def test_reponse_conforme_est_classee() -> None:
    faux = _FauxInterrogateur(renvoie=SortieModele(categorie="contact", confiance=0.82))
    resultat = classifier_signalement(DOCUMENT, interroger=faux)
    assert isinstance(resultat, ResultatClassification)
    assert resultat.categorie is FindingCategory.contact
    assert resultat.confiance == 0.82
    assert resultat.repli is False
    assert resultat.raison is None


def test_un_seul_appel_sans_reprise_delai_serre() -> None:
    # Contrat d'appel : un seul appel, reprise=False, délai serré, schéma SortieModele.
    faux = _FauxInterrogateur(renvoie=SortieModele(categorie="photo", confiance=0.5))
    classifier_signalement(DOCUMENT, interroger=faux)
    assert len(faux.appels) == 1
    appel = faux.appels[0]
    assert appel["reprise"] is False
    assert appel["delai_s"] == DELAI_CLASSIFICATION_S == 25.0
    assert appel["schema"] is SortieModele
    assert appel["systeme"]  # une consigne système est bien transmise
    # Le texte masqué du document figure dans le prompt (entre délimiteurs).
    assert "[PERSON_1]" in appel["prompt"]


@pytest.mark.parametrize(
    "valeur",
    ["contact", "old_account", "leaked_password", "identity", "photo", "other"],
)
def test_toutes_les_categories_valides_sont_mappees(valeur: str) -> None:
    faux = _FauxInterrogateur(renvoie=SortieModele(categorie=valeur, confiance=0.7))
    resultat = classifier_signalement(DOCUMENT, interroger=faux)
    assert resultat.categorie is FindingCategory(valeur)
    assert resultat.repli is False


def test_sortie_non_conforme_replie_sur_other() -> None:
    # La passerelle lève SortieNonConforme (JSON/schéma invalide) -> repli déterministe.
    faux = _FauxInterrogateur(leve=SortieNonConforme("schéma non respecté"))
    resultat = classifier_signalement(DOCUMENT, interroger=faux)
    assert resultat.categorie is FindingCategory.other
    assert resultat.confiance == 0.0
    assert resultat.repli is True
    assert "SortieNonConforme" in resultat.raison


def test_categorie_inconnue_replie_sur_other() -> None:
    # Schéma respecté mais catégorie inventée : repli, motif distinct de « non conforme ».
    faux = _FauxInterrogateur(renvoie=SortieModele(categorie="spam", confiance=0.95))
    resultat = classifier_signalement(DOCUMENT, interroger=faux)
    assert resultat.categorie is FindingCategory.other
    assert resultat.confiance == 0.0
    assert resultat.repli is True
    assert "inconnue" in resultat.raison
    assert "spam" in resultat.raison


def test_delai_depasse_replie_sur_other() -> None:
    faux = _FauxInterrogateur(leve=DelaiDepasse("délai dépassé au-delà de 25 s"))
    resultat = classifier_signalement(DOCUMENT, interroger=faux)
    assert resultat.categorie is FindingCategory.other
    assert resultat.confiance == 0.0
    assert resultat.repli is True
    assert "DelaiDepasse" in resultat.raison


@pytest.mark.parametrize("erreur", [ErreurReseau("réseau"), ModeleIndisponible("404")])
def test_autres_erreurs_passerelle_replient_aussi(erreur: Exception) -> None:
    # Toute ErreurPasserelle mène au repli (pas seulement délai/schéma).
    faux = _FauxInterrogateur(leve=erreur)
    resultat = classifier_signalement(DOCUMENT, interroger=faux)
    assert resultat.repli is True
    assert resultat.categorie is FindingCategory.other
    assert len(faux.appels) == 1  # un seul appel, jamais de boucle de relance
