"""Données de test du paquet persona : données ENTIÈREMENT INVENTÉES.

Aucune valeur réelle : noms, e-mails, téléphones et domaines sont fictifs
(domaines en `.example` / `.test`, numéros factices).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from app.contracts_models import (
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    IdentifierKind,
    Severity,
    VerifiedIdentifier,
    sha256_hex,
)
from app.persona import TrouvailleDatee

USER = "user-fictif-1"
AUTRE = "user-fictif-2"
CLE = b"k" * 32
CLE_AUTRE = b"z" * 32
VERIFIE_LE = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
CAPTURE_1 = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
CAPTURE_2 = datetime(2026, 11, 25, 8, 0, tzinfo=UTC)
CONSTRUIT_LE = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)

# Valeurs vérifiées fictives : elles ne doivent JAMAIS apparaître dans une fiche.
NOM = "Nour Fictif"
EMAIL = "nour.fictif@exemple.test"
TELEPHONE = "+216 20 000 111"
PSEUDO = "nour_fictif"
VILLE = "Villefictive"
EMPLOYEUR = "Entreprise Imaginaire"
ETABLISSEMENT = "Ecole Inventee"
VALEURS = (NOM, EMAIL, TELEPHONE, "20000111", PSEUDO, VILLE, EMPLOYEUR, ETABLISSEMENT)


def ident(kind: IdentifierKind, value: str, user: str = USER) -> VerifiedIdentifier:
    return VerifiedIdentifier(user_id=user, kind=kind, value=value, verified_at=VERIFIE_LE,
                              method="otp")


def identifiants_verifies() -> list[VerifiedIdentifier]:
    return [
        ident(IdentifierKind.name, NOM),
        ident(IdentifierKind.email, EMAIL),
        ident(IdentifierKind.phone, TELEPHONE),
        ident(IdentifierKind.handle, PSEUDO),
        ident(IdentifierKind.city, VILLE),
        ident(IdentifierKind.employer, EMPLOYEUR),
        ident(IdentifierKind.school, ETABLISSEMENT),
    ]


def trouvaille(
    fid: str,
    *,
    domaine: str = "annuaire.example",
    chemin: str = "/fiche/123",
    extrait: str = "Profil de <USER_PERSON>, courriel <USER_EMAIL>.",
    mode: CaptureMode = CaptureMode.public_page,
    proba: float = 0.9,
    capture: datetime = CAPTURE_1,
    trouves: Sequence[VerifiedIdentifier] = (),
    status: FindingStatus = FindingStatus.confirmed,
    user: str = USER,
    categorie: FindingCategory = FindingCategory.contact,
) -> TrouvailleDatee:
    finding = Finding(
        id=fid,
        user_id=user,
        capture_id=f"cap-{fid}",
        source=CaptureSource(url=f"https://{domaine}{chemin}", domain=domaine, mode=mode),
        capture_hash=sha256_hex(fid),
        masked_excerpt=extrait,
        category=categorie,
        severity=Severity.medium,
        er=ErScore(probability=proba),
        status=status,
    )
    return TrouvailleDatee(finding=finding, fetched_at=capture, identifiants=tuple(trouves))


def horloge() -> datetime:
    return CONSTRUIT_LE
