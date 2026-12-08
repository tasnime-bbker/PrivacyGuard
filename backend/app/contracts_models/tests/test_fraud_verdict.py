"""Tests du contrat I-14 FraudVerdict (données inventées)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.contracts_models import (
    ExposureMatch,
    FindingCategory,
    FraudSignal,
    FraudSignalName,
    FraudVerdict,
    RecommendationCode,
    Severity,
)

ANALYSED_AT = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


def _signal(name: FraudSignalName, points: int, family: str = "linguistic") -> FraudSignal:
    return FraudSignal(name=name, family=family, points=points, explanation="phrase figée")


def _verdict(**over: object) -> FraudVerdict:
    values: dict[str, object] = {
        "analysis_id": "an-1",
        "analysed_at": ANALYSED_AT,
        "bareme_version": "v1",
        "score": 45,
        "level": Severity.medium,
        "signals": [
            _signal(FraudSignalName.demande_identifiants, 30),
            _signal(FraudSignalName.urgence, 15),
        ],
        "linguistic_status": "ok",
        "technical_status": "ok",
        "exposure": [ExposureMatch(finding_id="f-1", category=FindingCategory.contact,
                                   identifier_type="EMAIL")],
        "recommendations": [RecommendationCode.ne_pas_cliquer],
        "already_clicked": [RecommendationCode.changer_mot_de_passe],
        "model": "qwen2.5:7b",
        "duration_ms": 9000,
    }
    values.update(over)
    return FraudVerdict(**values)


def test_valid_verdict() -> None:
    verdict = _verdict()
    assert verdict.score == 45
    assert verdict.bareme_version == "v1"


def test_score_must_equal_sum_of_points() -> None:
    with pytest.raises(ValidationError, match="somme"):
        _verdict(score=50)


def test_score_is_capped_at_100() -> None:
    signals = [
        _signal(FraudSignalName.demande_identifiants, 30),
        _signal(FraudSignalName.demande_paiement, 25),
        _signal(FraudSignalName.identifiants_dans_url, 25, "technical"),
        _signal(FraudSignalName.ressemble_marque_connue, 25, "technical"),
    ]
    assert _verdict(signals=signals, score=100, level=Severity.critical).score == 100


def test_empty_verdict_scores_zero() -> None:
    assert _verdict(signals=[], score=0, level=Severity.low).score == 0


def test_duplicate_signal_rejected() -> None:
    signals = [_signal(FraudSignalName.urgence, 15), _signal(FraudSignalName.urgence, 15)]
    with pytest.raises(ValidationError, match="une fois"):
        _verdict(signals=signals, score=30)


def test_extra_field_rejected() -> None:
    with pytest.raises(ValidationError):
        _verdict(message_text="contenu")


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValidationError):
        _verdict(analysed_at=datetime(2026, 12, 7, 10, 0))


def test_datetime_normalised_to_utc() -> None:
    verdict = _verdict(analysed_at=datetime(2026, 12, 7, 11, 0,
                                            tzinfo=timezone(timedelta(hours=1))))
    assert verdict.analysed_at == ANALYSED_AT


def test_explanation_with_cleartext_pii_rejected() -> None:
    with pytest.raises(ValidationError):
        FraudSignal(name=FraudSignalName.urgence, family="linguistic", points=15,
                    explanation="écrire à quelqu.un@exemple.test")


def test_unknown_identifier_type_rejected() -> None:
    with pytest.raises(ValidationError):
        ExposureMatch(finding_id="f-1", category=FindingCategory.contact,
                      identifier_type="PASSWORD")


def test_json_round_trip() -> None:
    verdict = _verdict()
    again = FraudVerdict.model_validate_json(verdict.model_dump_json())
    assert again == verdict


def test_schema_has_no_free_text_fields() -> None:
    # Le contrat ne doit porter aucun champ de contenu du message.
    props = FraudVerdict.model_json_schema()["properties"]
    for forbidden in ("text", "url", "domain", "message", "masked_text"):
        assert forbidden not in props
    assert json.dumps(props)  # sérialisable


def test_v2_signal_names_accepted() -> None:
    # Gabarit v2 : deux signaux linguistiques ajoutés au contrat (non encore fusionné).
    signals = [_signal(FraudSignalName.promesse_irrealiste, 20),
               _signal(FraudSignalName.secret_ou_isolement, 20)]
    verdict = _verdict(signals=signals, score=40, bareme_version="v2")
    assert FraudVerdict.model_validate_json(verdict.model_dump_json()) == verdict
