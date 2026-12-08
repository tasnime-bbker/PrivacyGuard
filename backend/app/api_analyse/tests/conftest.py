"""Fixtures de l'espace d'analyse — données INVENTÉES uniquement (domaines .example / .test).

Le masqueur et le classeur sont des doubles : la suite tourne sans Presidio, sans
spaCy et sans modèle local, comme en CI.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from app.classification.classification import ResultatClassification
from app.contracts_models import (
    FindingCategory,
    IdentifierKind,
    MaskedDocument,
    VerifiedIdentifier,
)

from ..chaine import Masquage

QUAND = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
USER = "00000000-0000-0000-0000-00000000b001"

NOM = "Personne Fictive"
EMAIL = "personne.fictive@exemple.test"
PSEUDO = "personne_fictive"

_JETON = {"name": "PERSON", "email": "EMAIL", "phone": "PHONE", "handle": "HANDLE"}


def faux_masqueur(texte: str, identifiants: Sequence[VerifiedIdentifier],
                  lang: str) -> Masquage | None:
    """Remplace chaque identifiant retrouvé par un jeton <USER_T> ; None si aucun."""
    sortie = texte
    retrouves: list[int] = []
    for indice, ident in enumerate(identifiants):
        motif = re.compile(re.escape(ident.value), re.IGNORECASE)
        if motif.search(sortie):
            retrouves.append(indice)
            sortie = motif.sub(f"<USER_{_JETON[ident.kind.value]}>", sortie)
    if not retrouves:
        return None
    return Masquage(texte=sortie, retrouves=tuple(retrouves))


class FauxClasseur:
    """Classe « contact » si un jeton e-mail est présent, sinon « identity ».

    `repli=True` simule un modèle local absent. Les textes reçus sont gardés pour
    vérifier qu'aucune valeur en clair n'est jamais envoyée.
    """

    def __init__(self, repli: bool = False) -> None:
        self.repli = repli
        self.recus: list[str] = []

    def __call__(self, document: MaskedDocument) -> ResultatClassification:
        self.recus.append(document.text)
        if self.repli:
            return ResultatClassification(categorie=FindingCategory.other, confiance=0.0,
                                          repli=True, raison="passerelle : ErreurReseau")
        categorie = (FindingCategory.contact if "<USER_EMAIL>" in document.text
                     else FindingCategory.identity)
        return ResultatClassification(categorie=categorie, confiance=0.9, repli=False)


@pytest.fixture
def identite() -> dict:
    return {"name": NOM, "email": EMAIL, "phone": None}


@pytest.fixture
def candidats() -> list[dict]:
    return [{"id": "c1", "platform": "LinkedIn",
             "profile": f"https://reseau-pro.example/in/{PSEUDO}",
             "display_name": NOM, "headline": "Ingénieure", "status": "needs_confirmation"}]


@pytest.fixture
def instantane(candidats) -> dict:
    """Un résultat de collecte miniature, entièrement inventé."""
    return {
        "results": [
            {"title": f"{NOM} - annuaire", "url": "https://annuaire.example/fiche-1",
             "domain": "annuaire.example", "category": "people-search / data broker",
             "snippet": f"{NOM}, joignable à {EMAIL}, pseudo {PSEUDO}"},
            {"title": "Aucun rapport", "url": "https://blog.example/billet",
             "domain": "blog.example", "category": "other website",
             "snippet": "Un billet qui ne parle de personne de connu."},
        ],
        "selected_candidates": candidats,
        "agent_runs": [
            {"source": "facebook", "platform": "Facebook", "state": "complete",
             "posts": [
                 {"text": f"Merci à tous pour ce projet, {NOM}", "shared_text": "",
                  "date": "2026-11-02 10:00:00", "url": "https://social.example/p/1"},
                 {"text": "", "shared_text": "", "date": "",
                  "url": "https://social.example/p/2"},
             ]},
        ],
    }


@pytest.fixture
def identifiants() -> list[VerifiedIdentifier]:
    def vi(kind: IdentifierKind, value: str) -> VerifiedIdentifier:
        return VerifiedIdentifier(user_id=USER, kind=kind, value=value, verified_at=QUAND,
                                  method="test")
    return [vi(IdentifierKind.name, NOM), vi(IdentifierKind.email, EMAIL),
            vi(IdentifierKind.handle, PSEUDO)]
