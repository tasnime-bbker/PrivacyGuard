"""FR-S73 — historique chiffré des évaluations, comparaison, rapport mensuel.

Le chiffreur est un FAUX de test (coffre en mémoire) : aucune cryptographie maison.
Le vrai chiffreur (AES-GCM par propriétaire, A) se branche derrière le protocole
`Chiffreur`, comme pour `DepotPersona`. Données entièrement fictives.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.contracts_models import (
    CaptureMode,
    FindingCategory,
    FindingStatus,
    RiskAssessment,
    RiskScenario,
)
from app.persona import AccesRefuse
from app.risk.exposition import EntreeRisque, evaluer_risque
from app.risk.historique import (
    BUT_RISQUE,
    ComparaisonRisque,
    DepotRisque,
    RapportMensuel,
    comparer,
    construire_rapport_mensuel,
)
from app.risk.tests.donnees_exposition import AUTRE_USER, USER, trouvaille


class FauxChiffreur:
    """Coffre en mémoire : rend un jeton opaque, vérifie propriétaire et finalité."""

    def __init__(self) -> None:
        self.coffre: dict[str, tuple[str, str, object]] = {}

    def encrypt(self, owner: str, value: object, purpose: str) -> str:
        jeton = f"chiffre-{len(self.coffre) + 1}"
        self.coffre[jeton] = (owner, purpose, json.loads(json.dumps(value)))
        return jeton

    def decrypt(self, owner: str, value: str, purpose: str) -> object:
        proprietaire, finalite, contenu = self.coffre[value]
        if proprietaire != owner or finalite != purpose:
            raise ValueError("authentification du chiffré impossible")
        return contenu


def _evaluation(quand: datetime, *ids: str, user: str = USER) -> RiskAssessment:
    entrees = [EntreeRisque(trouvaille(fid, FindingCategory.contact, CaptureMode.search_api,
                                       0.9, FindingStatus.confirmed, user=user),
                            publiee_le=quand - timedelta(days=30)) for fid in ids]
    return evaluer_risque(user, entrees, types_persona={}, horloge=lambda: quand)


T1 = datetime(2026, 11, 3, 9, 0, tzinfo=UTC)
T2 = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
T3 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


@pytest.fixture
def chiffreur() -> FauxChiffreur:
    return FauxChiffreur()


@pytest.fixture
def depot(chiffreur: FauxChiffreur) -> DepotRisque:
    return DepotRisque(chiffreur)


# --- Dépôt : chiffré, réservé au propriétaire, effaçable --------------------------------
def test_owner_records_and_reads_history_in_time_order(depot: DepotRisque) -> None:
    deuxieme, premiere = _evaluation(T2, "f1", "f2"), _evaluation(T1, "f1")
    depot.enregistrer(USER, deuxieme)
    depot.enregistrer(USER, premiere)
    assert depot.historique(USER, USER) == [premiere, deuxieme]
    assert depot.derniere(USER, USER) == deuxieme


def test_store_keeps_only_ciphertext(depot: DepotRisque, chiffreur: FauxChiffreur) -> None:
    depot.enregistrer(USER, _evaluation(T1, "f1"))
    stocke = json.dumps(list(depot.chiffres().values()))
    assert "f1" not in stocke and USER not in stocke
    assert all(finalite == BUT_RISQUE for _, finalite, _ in chiffreur.coffre.values())


@pytest.mark.parametrize("action", ["enregistrer", "historique", "derniere", "exporter",
                                    "effacer"])
def test_another_user_is_refused(depot: DepotRisque, action: str) -> None:
    evaluation = _evaluation(T1, "f1")
    depot.enregistrer(USER, evaluation)
    with pytest.raises(AccesRefuse):
        if action == "enregistrer":
            depot.enregistrer(AUTRE_USER, evaluation)
        else:
            getattr(depot, action)(AUTRE_USER, USER)
    assert depot.historique(USER, USER) == [evaluation]


def test_empty_requester_is_refused(depot: DepotRisque) -> None:
    with pytest.raises(AccesRefuse):
        depot.historique("", USER)


def test_ciphertext_of_another_owner_is_refused(depot: DepotRisque) -> None:
    depot.enregistrer(USER, _evaluation(T1, "f1"))
    depot._chiffres[AUTRE_USER] = list(depot._chiffres[USER])  # chiffré déplacé
    with pytest.raises(AccesRefuse):
        depot.historique(AUTRE_USER, AUTRE_USER)


def test_export_is_the_owner_history_in_json(depot: DepotRisque) -> None:
    premiere = _evaluation(T1, "f1")
    depot.enregistrer(USER, premiere)
    exporte = json.loads(depot.exporter(USER, USER))
    assert [RiskAssessment.model_validate_json(json.dumps(e)) for e in exporte] == [premiere]
    assert depot.exporter(AUTRE_USER, AUTRE_USER) is None


def test_erasure_is_total(depot: DepotRisque) -> None:
    depot.enregistrer(USER, _evaluation(T1, "f1"))
    depot.enregistrer(USER, _evaluation(T2, "f1", "f2"))
    assert depot.effacer(USER, USER) == 2
    assert depot.historique(USER, USER) == []
    assert depot.derniere(USER, USER) is None
    assert USER not in depot.chiffres()
    assert depot.effacer(USER, USER) == 0


def test_logs_carry_no_identifier(depot: DepotRisque, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    depot.enregistrer(USER, _evaluation(T1, "f1"))
    depot.historique(USER, USER)
    with pytest.raises(AccesRefuse):
        depot.historique(AUTRE_USER, USER)
    depot.effacer(USER, USER)
    journal = caplog.text
    assert journal and USER not in journal and AUTRE_USER not in journal and "f1" not in journal


# --- Comparaison -------------------------------------------------------------------------
def test_compare_gives_score_deltas_and_appeared_and_gone_findings() -> None:
    avant, apres = _evaluation(T1, "f1", "f2"), _evaluation(T2, "f2", "f3", "f4")
    comparaison = comparer(avant, apres)
    assert isinstance(comparaison, ComparaisonRisque)
    assert comparaison.ecart_global == apres.global_score - avant.global_score
    assert tuple(e.scenario for e in comparaison.ecarts_scenarios) == tuple(RiskScenario)
    for ecart, a, b in zip(comparaison.ecarts_scenarios, avant.scenarios, apres.scenarios,
                           strict=True):
        assert (ecart.avant, ecart.apres, ecart.ecart) == (a.score, b.score, b.score - a.score)
    assert comparaison.apparues == ("f3", "f4")
    assert comparaison.disparues == ("f1",)
    assert comparaison.meme_bareme


def test_compare_identical_assessments_is_zero() -> None:
    evaluation = _evaluation(T1, "f1")
    comparaison = comparer(evaluation, evaluation)
    assert comparaison.ecart_global == 0
    assert all(e.ecart == 0 for e in comparaison.ecarts_scenarios)
    assert comparaison.apparues == comparaison.disparues == ()


def test_compare_refuses_two_users_and_reversed_order() -> None:
    with pytest.raises(ValueError):
        comparer(_evaluation(T1, "f1"), _evaluation(T2, "f1", user=AUTRE_USER))
    with pytest.raises(ValueError):
        comparer(_evaluation(T2, "f1"), _evaluation(T1, "f1"))


def test_compare_flags_a_change_of_bareme() -> None:
    avant = _evaluation(T1, "f1")
    apres = _evaluation(T2, "f1").model_copy(update={"bareme_version": "exposition-v2"})
    assert not comparer(avant, apres).meme_bareme


# --- Rapport mensuel ------------------------------------------------------------------------
def test_monthly_report_compares_first_and_last_of_the_month() -> None:
    historique = [_evaluation(T1, "f1"), _evaluation(T2, "f1", "f2"), _evaluation(T3, "f2")]
    rapport = construire_rapport_mensuel(USER, 2026, 11, historique)
    assert isinstance(rapport, RapportMensuel)
    assert (rapport.mois, rapport.evaluations) == ("2026-11", 2)
    assert (rapport.score_debut, rapport.score_fin) == (historique[0].global_score,
                                                         historique[1].global_score)
    assert rapport.niveau_fin == historique[1].level
    assert rapport.comparaison == comparer(historique[0], historique[1])
    assert rapport.apparues == 1 and rapport.disparues == 0
    premiere = historique[1].actions[0]
    assert rapport.action_prioritaire == (premiere.code, premiere.gain)


def test_monthly_report_is_none_without_assessment() -> None:
    assert construire_rapport_mensuel(USER, 2026, 10, [_evaluation(T1, "f1")]) is None


def test_monthly_report_holds_codes_and_numbers_only() -> None:
    rapport = construire_rapport_mensuel(USER, 2026, 11, [_evaluation(T1, "f1")])
    assert rapport is not None
    contenu = json.dumps(rapport.en_dict())
    assert "f1" not in contenu  # des comptes, pas d'identifiants de trouvailles
    assert set(rapport.en_dict()) == {
        "user_id", "mois", "bareme_version", "evaluations", "score_debut", "score_fin",
        "niveau_fin", "ecart_global", "ecarts_scenarios", "apparues", "disparues",
        "meme_bareme", "action_prioritaire"}


def test_monthly_report_refuses_another_user_and_bad_month() -> None:
    with pytest.raises(ValueError):
        construire_rapport_mensuel(USER, 2026, 11, [_evaluation(T1, "f1", user=AUTRE_USER)])
    with pytest.raises(ValueError):
        construire_rapport_mensuel(USER, 2026, 13, [])
