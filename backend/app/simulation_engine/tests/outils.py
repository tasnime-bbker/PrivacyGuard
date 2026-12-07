"""Outils communs aux tests du moteur de simulation (B6). Données fictives seulement.

`charger` importe un module DANS le corps du test : tant que le module n'existe pas,
le test ÉCHOUE avec « moteur absent » au lieu d'une erreur de collecte ou de fixture.
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime
from types import ModuleType

import pytest

from app.contracts_models import InterestCategory, PersonaAttributeKind, ServiceCategory
from app.persona.vue_masquee import PersonaMasquee

K = PersonaAttributeKind
TYPES = ("colis", "banque_fictive", "support_technique", "offre_emploi", "reseau_social",
         "remboursement", "fausse_facture", "code_qr")   # ordre de FR-P04
NIVEAUX = (1, 2, 3, 4, 5)
LANGUES = ("fr", "en")
JETONS_PERSONA = ("<USER_PERSON>", "<USER_EMAIL>", "<USER_PHONE>", "<USER_HANDLE>")
USER = "user-fictif-sim-01"
INSTANT = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
LIEN = "https://app.exemple.test/entrainement/sim-0001"
# Valeurs CANARIS fictives : elles ne doivent apparaître que dans le message assemblé.
VALEURS = {
    "<USER_PERSON>": "Canari Fictif",
    "<USER_EMAIL>": "canari.fictif@exemple.test",
    "<USER_PHONE>": "+216 00 000 000",
    "<USER_HANDLE>": "canari_fictif",
}


def charger(nom: str) -> ModuleType:
    """Importe `nom` ; tant qu'il n'existe pas, le test ÉCHOUE (et n'erre pas)."""
    try:
        return importlib.import_module(nom)
    except ModuleNotFoundError as exc:
        pytest.fail(f"moteur absent : {exc.name} (Phase 1b de B6)")


def horloge() -> datetime:
    return INSTANT


def persona(
    *,
    jetons: tuple[str, ...] = JETONS_PERSONA,
    sans_jeton: tuple[PersonaAttributeKind, ...] = (K.ville, K.employeur, K.etablissement),
    services: tuple[ServiceCategory, ...] = (
        ServiceCategory.commerce_en_ligne, ServiceCategory.reseau_social,
        ServiceCategory.emploi, ServiceCategory.messagerie),
    interets: tuple[InterestCategory, ...] = (InterestCategory.sport,),
    relations: dict[str, int] | None = None,
    scenarios: tuple = (),
) -> PersonaMasquee:
    """Persona masquée fictive : jetons et codes seulement, aucune valeur."""
    return PersonaMasquee(
        jetons=jetons,
        attributs_sans_jeton=sans_jeton,
        centres_interet=interets,
        services=services,
        relations=dict(relations or {}),
        scenarios=tuple(scenarios),
    )


PERSONA_VIDE = dict(jetons=(), sans_jeton=(), services=(), interets=())
TOUS_AUTORISES = frozenset(PersonaAttributeKind)
