"""Débrief annoté (FR-P09), sans modèle et sans texte libre.

`construire_debrief(message, outcome, indices_coches=None)` :
- sans cases cochées : source `evenement`, état déduit de l'issue (signale → repere,
  clique → manque, ignore → non_evalue) ;
- avec cases cochées (codes seulement : code, champ, début) : source `coches`, chaque
  indice du message est repéré s'il est coché, sinon manqué ; un indice coché absent
  du message est refusé (ValueError).
Les indices du débrief sont ceux du message : même ordre, mêmes plages.
Recommandations : table figée `debrief-v1`, codes de B7 seulement, sans doublon, ordre
fixe.
"""

from __future__ import annotations

import inspect
import itertools
import logging

import pytest

from app.contracts_models import RecommendationCode
from app.contracts_models.simulation import (
    STATE_FROM_EVENT,
    ClueCode,
    ClueField,
    ClueState,
    DebriefOutcome,
    DebriefSource,
    SimulationDebrief,
)

from .outils import LANGUES, NIVEAUX, TYPES, charger
from .outils_llm import generer, reference

OUT = DebriefOutcome
R = RecommendationCode
C = ClueCode


def debrief():
    return charger("app.simulation_engine.debrief")


def _message(t: str = "colis", d: int = 3, lang: str = "fr"):
    return reference(t, d, lang)


def _cle(c) -> tuple:
    return (c.code, c.field, c.start)


def _meme_indices(deb: SimulationDebrief, msg) -> None:
    assert [(c.code, c.field, c.start, c.end) for c in deb.clues] == \
        [(c.code, c.field, c.start, c.end) for c in msg.clues]


def _valide(deb: SimulationDebrief) -> None:
    assert SimulationDebrief.model_validate_json(deb.model_dump_json()) == deb


# --- Débrief par événement ---------------------------------------------------------------------
@pytest.mark.parametrize("outcome", list(OUT))
def test_event_debrief_states_follow_the_outcome(outcome: DebriefOutcome) -> None:
    m = debrief()
    msg = _message()
    deb = m.construire_debrief(msg, outcome)
    assert deb.simulation_id == msg.simulation_id
    assert deb.outcome == outcome and deb.source == DebriefSource.evenement
    assert deb.clues and all(c.state == STATE_FROM_EVENT[outcome] for c in deb.clues)
    _meme_indices(deb, msg)
    _valide(deb)


def test_event_states_are_the_frozen_ones() -> None:
    m = debrief()
    msg = _message()
    etats = {o: {c.state for c in m.construire_debrief(msg, o).clues} for o in OUT}
    assert etats == {OUT.signale: {ClueState.repere}, OUT.clique: {ClueState.manque},
                     OUT.ignore: {ClueState.non_evalue}}


# --- Débrief par cases cochées -----------------------------------------------------------------
@pytest.mark.parametrize("outcome", list(OUT))
def test_all_clues_checked_are_all_spotted(outcome: DebriefOutcome) -> None:
    m = debrief()
    msg = _message()
    deb = m.construire_debrief(msg, outcome, [_cle(c) for c in msg.clues])
    assert deb.source == DebriefSource.coches
    assert [c.state for c in deb.clues] == [ClueState.repere] * len(msg.clues)
    _meme_indices(deb, msg)
    _valide(deb)


def test_nothing_checked_is_all_missed() -> None:
    m = debrief()
    msg = _message()
    deb = m.construire_debrief(msg, OUT.signale, [])
    assert deb.source == DebriefSource.coches
    assert [c.state for c in deb.clues] == [ClueState.manque] * len(msg.clues)
    _valide(deb)


def test_partial_check() -> None:
    m = debrief()
    msg = _message()                       # colis 3 : paiement, urgence, domaine
    assert len(msg.clues) >= 3
    coches = {_cle(msg.clues[0]), _cle(msg.clues[2])}
    deb = m.construire_debrief(msg, OUT.ignore, coches)
    assert [c.state for c in deb.clues][:3] == [ClueState.repere, ClueState.manque,
                                                ClueState.repere]
    _meme_indices(deb, msg)
    _valide(deb)


def test_checked_order_and_duplicates_do_not_matter() -> None:
    m = debrief()
    msg = _message()
    cles = [_cle(c) for c in msg.clues]
    a = m.construire_debrief(msg, OUT.clique, cles)
    b = m.construire_debrief(msg, OUT.clique, list(reversed(cles)) + cles)
    assert a == b


@pytest.mark.parametrize("coche", [
    (C.faute_langue, ClueField.subject, 0),                # code absent du message
    (C.urgence, ClueField.subject, 0),                     # bon code, mauvais champ
    "decalage",                                            # bon code et champ, autre début
])
def test_checked_clue_not_in_message_is_refused(coche) -> None:
    m = debrief()
    msg = _message()
    if coche == "decalage":
        c = msg.clues[0]
        coche = (c.code, c.field, c.start + 1)
    with pytest.raises(ValueError):
        m.construire_debrief(msg, OUT.signale, [coche])


# --- Contrat et fidélité aux indices, gabarit ET modèle ---------------------------------------
def test_debrief_valid_on_every_template_message_and_outcome() -> None:
    m = debrief()
    nombre = 0
    for t, d, lang in itertools.product(TYPES, NIVEAUX, LANGUES):
        msg = _message(t, d, lang)
        for outcome in OUT:
            for coches in (None, [], [_cle(c) for c in msg.clues[::2]]):
                deb = m.construire_debrief(msg, outcome, coches)
                _meme_indices(deb, msg)
                _valide(deb)
                nombre += 1
    assert nombre == 80 * 3 * 3


@pytest.mark.parametrize("t, d, lang", [("colis", 3, "fr"), ("banque_fictive", 4, "en"),
                                        ("code_qr", 1, "fr"), ("fausse_facture", 3, "en")])
def test_debrief_on_model_generated_message(t: str, d: int, lang: str) -> None:
    m = debrief()
    msg = generer(t, d, lang)
    assert msg.generation == "llm"
    for outcome in OUT:
        deb = m.construire_debrief(msg, outcome)
        _meme_indices(deb, msg)
        _valide(deb)
    deb = m.construire_debrief(msg, OUT.signale, [_cle(msg.clues[0])])
    assert deb.clues[0].state == ClueState.repere
    _valide(deb)


# --- Recommandations : table figée debrief-v1 --------------------------------------------------
BASE = [R.verifier_par_canal_officiel]
APRES_SIGNALEMENT = BASE + [R.signaler_message, R.supprimer_message]
CLIC = BASE + [R.ne_pas_cliquer]
IDENTIFIANTS = [R.changer_mot_de_passe, R.activer_double_authentification,
                R.deconnecter_sessions]
PAIEMENT = [R.contacter_banque, R.surveiller_comptes]
APPAREIL = [R.analyser_appareil]


def _attendu(outcome: DebriefOutcome, codes: set) -> list:
    if outcome is not OUT.clique:
        return APRES_SIGNALEMENT
    attendu = list(CLIC)
    if C.demande_identifiants in codes:
        attendu += IDENTIFIANTS
    if C.demande_paiement in codes:
        attendu += PAIEMENT
    if codes & {C.piece_jointe_inattendue, C.code_qr_inattendu}:
        attendu += APPAREIL
    return attendu


def test_debrief_version_is_frozen() -> None:
    assert debrief().VERSION_DEBRIEF == "debrief-v1"


@pytest.mark.parametrize("outcome, codes, attendu", [
    (OUT.signale, set(), APRES_SIGNALEMENT),
    (OUT.ignore, set(), APRES_SIGNALEMENT),
    (OUT.signale, {C.demande_identifiants, C.demande_paiement}, APRES_SIGNALEMENT),
    (OUT.clique, set(), CLIC),
    (OUT.clique, {C.urgence, C.domaine_incoherent}, CLIC),
    (OUT.clique, {C.demande_identifiants}, CLIC + IDENTIFIANTS),
    (OUT.clique, {C.demande_paiement}, CLIC + PAIEMENT),
    (OUT.clique, {C.piece_jointe_inattendue}, CLIC + APPAREIL),
    (OUT.clique, {C.code_qr_inattendu}, CLIC + APPAREIL),
    (OUT.clique, {C.code_qr_inattendu, C.piece_jointe_inattendue}, CLIC + APPAREIL),
    (OUT.clique, set(C), CLIC + IDENTIFIANTS + PAIEMENT + APPAREIL),
])
def test_recommendation_table(outcome, codes, attendu) -> None:
    m = debrief()
    for ordre in (sorted(codes), sorted(codes, reverse=True)):   # ordre des indices indifférent
        assert m.recommandations(outcome, ordre) == attendu


def test_recommendations_of_every_template_message() -> None:
    m = debrief()
    for t, d, lang in itertools.product(TYPES, NIVEAUX, LANGUES):
        msg = _message(t, d, lang)
        codes = {c.code for c in msg.clues}
        for outcome in OUT:
            recos = m.construire_debrief(msg, outcome).recommendations
            assert recos == _attendu(outcome, codes), (t, d, lang, outcome)
            assert len(set(recos)) == len(recos)
            assert all(isinstance(r, RecommendationCode) for r in recos)
            # les cases cochées ne changent pas les recommandations
            assert m.construire_debrief(msg, outcome, []).recommendations == recos


def test_recommendations_cover_examples_from_the_templates() -> None:
    m = debrief()
    cas = {("code_qr", 1): CLIC + PAIEMENT + APPAREIL,
           ("banque_fictive", 1): CLIC + IDENTIFIANTS,
           ("fausse_facture", 3): CLIC + APPAREIL,
           ("colis", 5): CLIC}
    for (t, d), attendu in cas.items():
        assert m.construire_debrief(_message(t, d), OUT.clique).recommendations == attendu


# --- Aucun texte libre, rien dans les journaux --------------------------------------------------
def test_signature_has_no_free_text_parameter() -> None:
    m = debrief()
    assert list(inspect.signature(m.construire_debrief).parameters) == [
        "message", "outcome", "indices_coches"]


@pytest.mark.parametrize("outcome", ["j'ai cliqué sur le lien", "", None, 1])
def test_free_text_outcome_is_refused(outcome) -> None:
    m = debrief()
    with pytest.raises(ValueError):
        m.construire_debrief(_message(), outcome)


@pytest.mark.parametrize("coche", [
    ("Mon mot de passe est canari", ClueField.body, 0),
    (C.urgence, "dans le texte", 0),
    (C.urgence, ClueField.body, "0"),
    (C.urgence, ClueField.body, True),
    (C.urgence, ClueField.body),
    "urgence",
    (C.urgence, ClueField.body, 0, "commentaire libre"),
])
def test_free_text_in_checked_clues_is_refused(coche) -> None:
    m = debrief()
    with pytest.raises(ValueError):
        m.construire_debrief(_message(), OUT.signale, [coche])


def test_message_must_be_a_simulation_message() -> None:
    m = debrief()
    with pytest.raises((TypeError, ValueError)):
        m.construire_debrief(_message().model_dump(), OUT.signale)


def test_debrief_holds_only_codes() -> None:
    m = debrief()
    msg = _message()
    deb = m.construire_debrief(msg, OUT.clique, [_cle(msg.clues[0])])
    donnees = deb.model_dump(mode="json")
    assert set(donnees) == {"simulation_id", "outcome", "source", "clues", "recommendations"}
    for c in donnees["clues"]:
        assert set(c) == {"code", "field", "start", "end", "state"}
    assert msg.subject not in deb.model_dump_json() and msg.body not in deb.model_dump_json()


def test_nothing_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    m = debrief()
    msg = _message()
    with caplog.at_level(logging.DEBUG):
        for outcome in OUT:
            m.construire_debrief(msg, outcome)
            m.construire_debrief(msg, outcome, [_cle(msg.clues[0])])
        with pytest.raises(ValueError):
            m.construire_debrief(msg, OUT.signale, [("Mon mot de passe est canari",
                                                   ClueField.body, 0)])
    assert caplog.records == []
