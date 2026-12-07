"""Fixtures des tests de l'analyse de fraude.

Données INVENTÉES uniquement : marques et domaines fictifs (TLD réservé `.test`),
aucune personne réelle. Le masqueur et le modèle sont SIMULÉS : aucun appel réseau,
aucune pile spaCy.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from pydantic import BaseModel

from app.contracts_models import (
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    Severity,
    sha256_hex,
)
from app.fraud.linguistique import CONFIG_DEFAUT, SortieLinguistique

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_TEL = re.compile(r"\+?\d(?:[\s.\-]?\d){6,}")
_TYPE = {"email": "EMAIL", "phone": "PHONE", "name": "PERSON", "handle": "HANDLE"}


def faux_masqueur(texte: str, identifiants: Sequence[object], *, lang: str) -> str:
    """Masqueur simulé : identifiants de l'utilisateur → <USER_T>, autres PII → <OTHER_T_1>."""
    del lang
    for ident in identifiants:
        kind, valeur = ident["kind"], ident["value"]  # type: ignore[index]
        texte = texte.replace(valeur, f"<USER_{_TYPE[kind]}>")
    texte = _EMAIL.sub("<OTHER_EMAIL_1>", texte)
    return _TEL.sub("<OTHER_PHONE_1>", texte)


@dataclass
class FauxModele:
    """Interrogateur simulé : rend une sortie fixée, ou lève une erreur, et trace les appels."""

    sortie: SortieLinguistique | None = None
    erreur: Exception | None = None
    appels: list[dict[str, object]] = field(default_factory=list)

    def __call__(self, prompt: str, schema: type[BaseModel], **options: object) -> BaseModel:
        self.appels.append({"prompt": prompt, "schema": schema, **options})
        if self.erreur is not None:
            raise self.erreur
        assert self.sortie is not None
        return self.sortie


def sortie(schema: type[SortieLinguistique] = CONFIG_DEFAUT.schema,
           **vrais: bool) -> SortieLinguistique:
    """Sortie simulée du schéma du gabarit par défaut (v2), ou du schéma demandé."""
    valeurs = dict.fromkeys(schema.model_fields, False)
    valeurs.update(vrais)
    return schema(**valeurs)


def trouvaille(
    ident: str,
    extrait: str,
    *,
    mode: CaptureMode = CaptureMode.public_page,
    categorie: FindingCategory = FindingCategory.contact,
    statut: FindingStatus = FindingStatus.confirmed,
) -> Finding:
    return Finding(
        id=ident,
        user_id="u-test",
        capture_id=f"c-{ident}",
        source=CaptureSource(url="https://annuaire.exemple.test/fiche", domain="exemple.test",
                             mode=mode),
        capture_hash=sha256_hex(ident),
        masked_excerpt=extrait,
        category=categorie,
        severity=Severity.medium,
        er=ErScore(probability=0.9),
        status=statut,
    )


# Message d'hameçonnage fictif (marque inventée « Banque Orvane »).
PHISHING_FR = (
    "Banque Orvane : votre compte sera suspendu dans 24 heures. Confirmez votre mot "
    "de passe ici http://orvane-securite.test/login ou écrivez à support@orvane-aide.test"
).encode()
LEGITIME_FR = "Bonjour, votre rendez-vous de jeudi est confirmé. À bientôt.".encode()


@pytest.fixture
def faux_modele() -> FauxModele:
    return FauxModele(sortie=sortie())


@pytest.fixture
def masqueur():
    return faux_masqueur


@pytest.fixture
def fabrique_modele():
    return FauxModele


@pytest.fixture
def fabrique_sortie():
    return sortie


@pytest.fixture
def fabrique_trouvaille():
    return trouvaille


@pytest.fixture
def phishing_fr() -> bytes:
    return PHISHING_FR


@pytest.fixture
def legitime_fr() -> bytes:
    return LEGITIME_FR
