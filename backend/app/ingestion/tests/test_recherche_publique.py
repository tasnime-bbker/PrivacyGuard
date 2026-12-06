"""Tests de l'adaptateur recherche publique -> RawCapture.

Les échantillons sont construits à partir de la FORME réelle de la sortie de
`google_dork_agent.search_self` (clés searched / searched_type / category /
domain / exact_match / title / url / snippet), reprise des dicts représentatifs
de backend/tests/test_self_check_api.py. Aucun fichier réel n'est attendu : la
collègue ne partage pas ses données personnelles, et c'est la bonne attitude.

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.contracts_models import CaptureMode, RawCapture, sha256_hex
from app.ingestion import EntreeInvalide, capture_depuis_finding, captures_depuis_resultats

MOMENT = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)


def _finding(**overrides) -> dict:
    """Un finding Serper bien formé (nom trouvé sur une page publique)."""
    base = {
        "searched": "Jordan Lee",
        "searched_type": "name",
        "category": "social network",
        "domain": "example.org",
        "exact_match": True,
        "title": "Jordan Lee (@jlee) sur ExampleNet",
        "url": "https://example.org/jlee",
        "snippet": "Jordan Lee lives in Tunis and works at ExampleCorp.",
    }
    base.update(overrides)
    return base


def test_finding_valide_rend_rawcapture() -> None:
    capture = capture_depuis_finding(_finding(), user_id="user_0001", lang="en", moment=MOMENT)
    assert isinstance(capture, RawCapture)
    assert capture.user_id == "user_0001"
    assert capture.source.url == "https://example.org/jlee"
    assert capture.source.domain == "example.org"
    assert capture.source.mode is CaptureMode.search_api
    assert capture.http_status is None  # aucune page récupérée (ADR-0006)
    assert capture.title == "Jordan Lee (@jlee) sur ExampleNet"
    assert capture.raw_text == "Jordan Lee lives in Tunis and works at ExampleCorp."
    assert capture.lang == "en"
    assert capture.content_hash == sha256_hex(capture.raw_text)
    assert capture.fetched_at == MOMENT
    assert capture.retention_until == MOMENT + timedelta(days=90)


def test_capture_est_reversible_json() -> None:
    capture = capture_depuis_finding(_finding(), user_id="user_0001", lang="en", moment=MOMENT)
    assert RawCapture.model_validate_json(capture.model_dump_json()) == capture


def test_langue_arabe_detectee_sans_parametre() -> None:
    finding = _finding(title="ساره بوقارس", snippet="ساره بوقارس تعيش في تونس")
    capture = capture_depuis_finding(finding, user_id="user_0001", moment=MOMENT)
    assert capture.lang == "ar"


def test_langue_indeterminable_est_refusee() -> None:
    # Texte latin, aucune langue fournie : l'adaptateur ne devine pas fr/en et refuse.
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding(_finding(), user_id="user_0001", moment=MOMENT)


def test_lang_explicite_mal_formee_refusee() -> None:
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding(_finding(), user_id="user_0001", lang="EN", moment=MOMENT)


def test_url_manquante_refusee() -> None:
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding(_finding(url=""), user_id="user_0001", lang="en")


def test_url_non_http_refusee() -> None:
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding(_finding(url="ftp://example.org/x"), user_id="user_0001", lang="en")


def test_contenu_vide_refuse() -> None:
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding(_finding(snippet="   "), user_id="user_0001", lang="en")


def test_user_id_vide_refuse() -> None:
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding(_finding(), user_id="  ", lang="en")


def test_entree_non_mapping_refusee() -> None:
    with pytest.raises(EntreeInvalide):
        capture_depuis_finding("ceci n'est pas un finding", user_id="user_0001", lang="en")  # type: ignore[arg-type]


def test_domaine_deduit_si_absent() -> None:
    finding = _finding(domain="")
    capture = capture_depuis_finding(finding, user_id="user_0001", lang="en", moment=MOMENT)
    assert capture.source.domain == "example.org"


def test_champs_en_trop_absents_du_rawcapture() -> None:
    capture = capture_depuis_finding(_finding(), user_id="user_0001", lang="en", moment=MOMENT)
    dumped = capture.model_dump_json()
    for extra in ("searched", "searched_type", "category", "exact_match"):
        assert extra not in dumped


def test_identifiant_deterministe() -> None:
    a = capture_depuis_finding(_finding(), user_id="user_0001", lang="en", moment=MOMENT)
    b = capture_depuis_finding(_finding(), user_id="user_0001", lang="en", moment=MOMENT)
    c = capture_depuis_finding(_finding(url="https://example.org/autre"), user_id="user_0001", lang="en", moment=MOMENT)
    assert a.id == b.id
    assert a.id != c.id


def test_batch_rend_une_liste_de_captures() -> None:
    findings = [_finding(), _finding(url="https://example.org/second", searched="jordan@example.com")]
    captures = captures_depuis_resultats(findings, user_id="user_0001", lang="en", moment=MOMENT)
    assert len(captures) == 2
    assert all(isinstance(item, RawCapture) for item in captures)


def test_batch_refuse_tout_si_un_element_mal_forme() -> None:
    findings = [_finding(), _finding(url="")]
    with pytest.raises(EntreeInvalide):
        captures_depuis_resultats(findings, user_id="user_0001", lang="en", moment=MOMENT)
