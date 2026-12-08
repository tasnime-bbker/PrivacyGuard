"""Recommandations (FR-D09) : immédiates par niveau, parcours « j'ai déjà cliqué »."""

from __future__ import annotations

import pytest

from app.contracts_models import (
    FraudSignalName,
    RecommendationCode,
    Severity,
    contains_cleartext_pii,
)
from app.fraud.recommandations import PHRASES, deja_clique, immediates

R = RecommendationCode
S = FraudSignalName


def test_every_code_has_a_phrase() -> None:
    assert set(PHRASES) == set(RecommendationCode)
    for phrase in PHRASES.values():
        assert contains_cleartext_pii(phrase) is None


def test_low_level_only_suggests_checking() -> None:
    assert immediates(Severity.low) == [R.verifier_par_canal_officiel]


def test_high_and_critical_include_report_and_delete() -> None:
    for niveau in (Severity.high, Severity.critical):
        codes = immediates(niveau)
        assert {R.ne_pas_cliquer, R.signaler_message, R.supprimer_message} <= set(codes)


@pytest.mark.parametrize("niveau", list(Severity))
def test_already_clicked_never_empty(niveau: Severity) -> None:
    assert R.surveiller_comptes in deja_clique(niveau, [])


def test_credentials_request_leads_to_password_change() -> None:
    codes = deja_clique(Severity.medium, [S.demande_identifiants])
    assert {R.changer_mot_de_passe, R.activer_double_authentification,
            R.deconnecter_sessions} <= set(codes)
    assert R.contacter_banque not in codes


def test_payment_request_leads_to_bank() -> None:
    assert R.contacter_banque in deja_clique(Severity.medium, [S.demande_paiement])


def test_link_signal_leads_to_device_scan() -> None:
    assert R.analyser_appareil in deja_clique(Severity.low, [S.url_non_chiffree])
    assert R.analyser_appareil not in deja_clique(Severity.low, [S.urgence])


def test_high_level_covers_account_recovery() -> None:
    codes = deja_clique(Severity.high, [S.usurpation])
    assert {R.changer_mot_de_passe, R.analyser_appareil} <= set(codes)


def test_order_follows_enum() -> None:
    codes = deja_clique(Severity.critical, list(FraudSignalName))
    ordre = list(RecommendationCode)
    assert codes == sorted(codes, key=ordre.index)
