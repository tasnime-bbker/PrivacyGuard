"""Tests des modèles de contrats (validation stricte, aller-retour JSON)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.contracts_models import (
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    MaskedDocument,
    RawCapture,
    Severity,
    VerifiedIdentifier,
    sha256_hex,
)

FETCHED_AT = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
RETENTION_UNTIL = datetime(2026, 4, 15, 9, 30, tzinfo=UTC)
RAW_TEXT = "Annuaire : Sahar Bougares, Tunis."


def _capture_kwargs(source: CaptureSource) -> dict:
    return dict(
        id="cap_0001",
        user_id="user_0001",
        source=source,
        fetched_at=FETCHED_AT,
        http_status=200,
        title="Fiche",
        lang="fr",
        raw_text=RAW_TEXT,
        content_hash=sha256_hex(RAW_TEXT),
        retention_until=RETENTION_UNTIL,
    )


# --- Aller-retour JSON sans perte -------------------------------------------
def test_roundtrip_raw_capture(raw_capture: RawCapture) -> None:
    assert RawCapture.model_validate_json(raw_capture.model_dump_json()) == raw_capture


def test_roundtrip_finding(finding: Finding) -> None:
    assert Finding.model_validate_json(finding.model_dump_json()) == finding


def test_roundtrip_masked_document(masked_document: MaskedDocument) -> None:
    assert MaskedDocument.model_validate_json(masked_document.model_dump_json()) == masked_document


def test_roundtrip_verified_identifier(verified_identifier: VerifiedIdentifier) -> None:
    dumped = verified_identifier.model_dump_json()
    assert VerifiedIdentifier.model_validate_json(dumped) == verified_identifier


# --- Rejet des valeurs hors énumération -------------------------------------
@pytest.mark.parametrize("bad", ["fra", "f", "FR", "e1", "fr-FR", ""])
def test_reject_malformed_lang(source: CaptureSource, bad: str) -> None:
    kwargs = _capture_kwargs(source)
    kwargs["lang"] = bad
    with pytest.raises(ValidationError):
        RawCapture(**kwargs)


def test_lang_accepts_any_two_letters_but_flags_support(source: CaptureSource) -> None:
    kwargs = _capture_kwargs(source)
    kwargs["lang"] = "it"  # bien formé mais non traité -> accepté, is_supported=False
    capture = RawCapture(**kwargs)
    assert capture.lang == "it"
    assert capture.is_supported is False
    kwargs["lang"] = "ar"
    assert RawCapture(**kwargs).is_supported is True


def test_reject_unknown_category(source: CaptureSource) -> None:
    with pytest.raises(ValidationError):
        Finding(
            id="f1", user_id="u1", capture_id="c1", source=source,
            capture_hash=sha256_hex("x"), masked_excerpt="[PERSON_1]",
            category="spam", severity=Severity.low,
            er=ErScore(probability=0.5), status=FindingStatus.new,
        )


def test_reject_unknown_mode() -> None:
    with pytest.raises(ValidationError):
        CaptureSource(url="https://x.example", domain="x.example", mode="ftp")


def test_reject_unknown_identifier_kind(verified_identifier: VerifiedIdentifier) -> None:
    with pytest.raises(ValidationError):
        VerifiedIdentifier(
            user_id="u1", kind="passport", value="x",
            verified_at=FETCHED_AT, method="oauth",
        )


# --- Rejet d'une probabilité hors bornes ------------------------------------
@pytest.mark.parametrize("bad", [1.5, -0.1, 2.0])
def test_reject_probability_out_of_range(bad: float) -> None:
    with pytest.raises(ValidationError):
        ErScore(probability=bad)


def test_accept_probability_bounds() -> None:
    assert ErScore(probability=0.0).probability == 0.0
    assert ErScore(probability=1.0).probability == 1.0


# --- Rejet d'un extrait non masqué ------------------------------------------
@pytest.mark.parametrize(
    "leaky",
    [
        "Contactez Sahar à sahar.b@example.com",   # e-mail en clair
        "Numéro trouvé : 20 123 456",              # téléphone en clair
        "Appelez le 00216 20 123 456",             # international en clair
    ],
)
def test_reject_unmasked_finding_excerpt(source: CaptureSource, leaky: str) -> None:
    with pytest.raises(ValidationError):
        Finding(
            id="f1", user_id="u1", capture_id="c1", source=source,
            capture_hash=sha256_hex("x"), masked_excerpt=leaky,
            category=FindingCategory.contact, severity=Severity.low,
            er=ErScore(probability=0.5), status=FindingStatus.new,
        )


def test_reject_unmasked_masked_document() -> None:
    with pytest.raises(ValidationError):
        MaskedDocument(
            text="Mon mail est bob@example.net",
            tokens=[], source_capture_id="c1", lang="fr",
        )


# --- La table jeton -> valeur réelle n'est pas un champ ni injectable --------
def test_masked_document_field_set() -> None:
    assert set(MaskedDocument.model_fields) == {"text", "tokens", "source_capture_id", "lang"}


def test_masked_document_rejects_extra_mapping() -> None:
    # Tenter de glisser la table de correspondance échoue (extra interdit).
    with pytest.raises(ValidationError):
        MaskedDocument(
            text="[EMAIL_1]", tokens=["[EMAIL_1]"], source_capture_id="c1", lang="fr",
            mapping={"[EMAIL_1]": "alice@example.com"},
        )


def test_masked_document_dump_has_no_cleartext(masked_document: MaskedDocument) -> None:
    dumped = masked_document.model_dump_json()
    assert "@" not in dumped and "mapping" not in dumped


# --- UTC et bornes temporelles ----------------------------------------------
def test_reject_naive_datetime(source: CaptureSource) -> None:
    kwargs = _capture_kwargs(source)
    kwargs["fetched_at"] = datetime(2026, 1, 1, 0, 0)  # naïf
    with pytest.raises(ValidationError):
        RawCapture(**kwargs)


def test_reject_retention_before_fetch(source: CaptureSource) -> None:
    kwargs = _capture_kwargs(source)
    kwargs["retention_until"] = datetime(2025, 1, 1, tzinfo=UTC)
    with pytest.raises(ValidationError):
        RawCapture(**kwargs)


def test_datetime_normalised_to_utc(source: CaptureSource) -> None:
    kwargs = _capture_kwargs(source)
    # +01:00 doit être normalisé en UTC.
    kwargs["fetched_at"] = datetime(2026, 1, 15, 10, 30, tzinfo=timezone(timedelta(hours=1)))
    cap = RawCapture(**kwargs)
    assert cap.fetched_at.utcoffset().total_seconds() == 0
    assert cap.fetched_at == FETCHED_AT


# --- Empreinte content_hash -------------------------------------------------
def test_reject_bad_content_hash(source: CaptureSource) -> None:
    kwargs = _capture_kwargs(source)
    kwargs["content_hash"] = "pas-un-hash"
    with pytest.raises(ValidationError):
        RawCapture(**kwargs)


# --- http_status conditionnel au mode (élargissement, ADR-0006) -------------
# public_page est le SEUL mode qui récupère effectivement une page : lui seul
# exige http_status. search_api (extrait d'index), oauth, export_import et
# breach_api n'ont pas de statut de page. L'absence de http_status, avec
# source.mode présent, est une information, pas un trou.
def test_search_api_capture_valid_without_http_status() -> None:
    source = CaptureSource(url="https://ex.example/p", domain="ex.example", mode=CaptureMode.search_api)
    kwargs = _capture_kwargs(source)
    del kwargs["http_status"]
    capture = RawCapture(**kwargs)
    assert capture.http_status is None
    assert capture.source.mode is CaptureMode.search_api


def test_public_page_capture_requires_http_status() -> None:
    source = CaptureSource(url="https://ex.example/p", domain="ex.example", mode=CaptureMode.public_page)
    kwargs = _capture_kwargs(source)
    del kwargs["http_status"]
    with pytest.raises(ValidationError):
        RawCapture(**kwargs)


def test_http_status_bounds_still_enforced_when_present() -> None:
    # Les bornes 100-599 tiennent toujours quand le champ est fourni, quel que soit le mode.
    source = CaptureSource(url="https://ex.example/p", domain="ex.example", mode=CaptureMode.search_api)
    kwargs = _capture_kwargs(source)
    kwargs["http_status"] = 99
    with pytest.raises(ValidationError):
        RawCapture(**kwargs)
