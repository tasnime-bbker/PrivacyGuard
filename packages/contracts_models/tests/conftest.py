"""Fixtures communes aux tests du paquet de contrats.

Insère packages/ dans sys.path pour que `import contracts_models` fonctionne
quand pytest est lancé depuis packages/contracts_models/.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402
from contracts_models import (  # noqa: E402
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    IdentifierKind,
    MaskedDocument,
    RawCapture,
    Severity,
    VerifiedIdentifier,
    sha256_hex,
)

FETCHED_AT = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
RETENTION_UNTIL = datetime(2026, 4, 15, 9, 30, tzinfo=UTC)
RAW_TEXT = "Annuaire : Sahar Bougares, Tunis. Courriel masqué côté produit."


@pytest.fixture
def source() -> CaptureSource:
    return CaptureSource(
        url="https://annuaire.example/sahar",
        domain="annuaire.example",
        mode=CaptureMode.public_page,
    )


@pytest.fixture
def raw_capture(source: CaptureSource) -> RawCapture:
    return RawCapture(
        id="cap_0001",
        user_id="user_0001",
        source=source,
        fetched_at=FETCHED_AT,
        http_status=200,
        title="Fiche annuaire",
        lang="fr",
        raw_text=RAW_TEXT,
        content_hash=sha256_hex(RAW_TEXT),
        retention_until=RETENTION_UNTIL,
    )


@pytest.fixture
def finding(source: CaptureSource) -> Finding:
    return Finding(
        id="find_0001",
        user_id="user_0001",
        capture_id="cap_0001",
        source=source,
        capture_hash=sha256_hex(RAW_TEXT),
        masked_excerpt="Profil de [PERSON_1] à [LOCATION_1], courriel [EMAIL_1].",
        category=FindingCategory.contact,
        severity=Severity.medium,
        er=ErScore(probability=0.87, signals={"name_overlap": 0.9, "city_match": 0.8}),
        status=FindingStatus.to_review,
    )


@pytest.fixture
def masked_document() -> MaskedDocument:
    return MaskedDocument(
        text="Contactez [PERSON_1] à [EMAIL_1] ou au [PHONE_1].",
        tokens=["[PERSON_1]", "[EMAIL_1]", "[PHONE_1]"],
        source_capture_id="cap_0001",
        lang="fr",
    )


@pytest.fixture
def verified_identifier() -> VerifiedIdentifier:
    return VerifiedIdentifier(
        user_id="user_0001",
        kind=IdentifierKind.email,
        value="sahar.bougares@example.com",
        verified_at=FETCHED_AT,
        method="oauth",
    )
