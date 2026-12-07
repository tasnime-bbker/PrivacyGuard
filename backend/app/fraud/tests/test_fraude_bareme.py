"""Barème v1 (FR-D08) : valeurs figées, seuils, traçabilité de chaque point."""

from __future__ import annotations

import pytest

from app.contracts_models import FraudSignalName, Severity, contains_cleartext_pii
from app.fraud.bareme import (
    BAREME_FRAUDE_V1,
    BAREME_FRAUDE_V1_1,
    BAREMES,
    EXPLICATIONS,
    LINGUISTIQUES,
    est_fraude,
    niveau,
    score,
    signaux_notes,
)

S = FraudSignalName


def test_bareme_v1_is_frozen() -> None:
    # Garde-fou : le barème v1 est figé (ADR-0010). Toute modification = nouvelle version.
    assert BAREME_FRAUDE_V1.version == "v1"
    assert dict(BAREME_FRAUDE_V1.points) == {
        S.demande_identifiants: 30, S.demande_paiement: 25, S.usurpation: 20,
        S.urgence: 15, S.autorite: 10,
        S.identifiants_dans_url: 25, S.ressemble_marque_connue: 25, S.hote_mixte_ou_idn: 20,
        S.hote_invalide: 15, S.reply_to_different: 15,
        S.authentification_declaree_en_echec: 15, S.url_non_chiffree: 10,
    }
    assert (BAREME_FRAUDE_V1.seuil_medium, BAREME_FRAUDE_V1.seuil_high,
            BAREME_FRAUDE_V1.seuil_critical, BAREME_FRAUDE_V1.seuil_fraude) == (25, 50, 75, 50)


def test_bareme_v1_1_changes_only_payment_points() -> None:
    v1, v11 = BAREME_FRAUDE_V1, BAREME_FRAUDE_V1_1
    assert v11.version == "v1.1"
    differences = {s for s in FraudSignalName if v1.points[s] != v11.points[s]}
    assert differences == {S.demande_paiement}
    assert v11.points[S.demande_paiement] == 35
    assert (v11.seuil_medium, v11.seuil_high, v11.seuil_critical, v11.seuil_fraude) == (
        v1.seuil_medium, v1.seuil_high, v1.seuil_critical, v1.seuil_fraude)


def test_v1_1_payment_alone_stays_below_fraud_threshold() -> None:
    seul = score(signaux_notes([S.demande_paiement], BAREME_FRAUDE_V1_1))
    assert seul == 35 and not est_fraude(seul, BAREME_FRAUDE_V1_1)
    for pression in (S.urgence, S.usurpation):
        assert est_fraude(score(signaux_notes([S.demande_paiement, pression],
                                              BAREME_FRAUDE_V1_1)), BAREME_FRAUDE_V1_1)


def test_registry_lists_both_versions() -> None:
    assert dict(BAREMES) == {"v1": BAREME_FRAUDE_V1, "v1.1": BAREME_FRAUDE_V1_1}


def test_points_are_read_only() -> None:
    with pytest.raises(TypeError):
        BAREME_FRAUDE_V1.points[S.urgence] = 99  # type: ignore[index]


def test_every_signal_is_scored_and_explained() -> None:
    assert set(BAREME_FRAUDE_V1.points) == set(FraudSignalName)
    assert set(EXPLICATIONS) == set(FraudSignalName)


def test_explanations_are_pii_free() -> None:
    for phrase in EXPLICATIONS.values():
        assert contains_cleartext_pii(phrase) is None


@pytest.mark.parametrize(("valeur", "attendu"), [
    (0, Severity.low), (24, Severity.low), (25, Severity.medium), (49, Severity.medium),
    (50, Severity.high), (74, Severity.high), (75, Severity.critical), (100, Severity.critical),
])
def test_levels(valeur: int, attendu: Severity) -> None:
    assert niveau(valeur) is attendu


def test_binary_decision_threshold() -> None:
    assert not est_fraude(49)
    assert est_fraude(50)


def test_each_signal_counted_once_in_barème_order() -> None:
    notes = signaux_notes([S.urgence, S.demande_identifiants, S.urgence])
    assert [s.name for s in notes] == [S.demande_identifiants, S.urgence]
    assert [s.points for s in notes] == [30, 15]
    assert score(notes) == 45


def test_families() -> None:
    notes = signaux_notes(list(FraudSignalName))
    for signal in notes:
        assert signal.family == ("linguistic" if signal.name in LINGUISTIQUES else "technical")


def test_score_is_capped() -> None:
    assert score(signaux_notes(list(FraudSignalName))) == 100


def test_no_signal_scores_zero() -> None:
    assert score(signaux_notes([])) == 0
