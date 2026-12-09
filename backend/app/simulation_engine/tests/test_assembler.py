"""`assembler()` (FR-P06) : remplacement local des jetons au moment de l'envoi.

Appelé par A ou C avec les valeurs en mémoire ; B6 ne voit jamais de valeur réelle.
Refuse s'il manque une valeur, s'il reste un jeton, si une valeur de tiers
(`<OTHER_…>`) est fournie, si une valeur contient un saut de ligne, si le lien n'est
pas http(s). Ne journalise rien, n'affiche rien, ne cite jamais une valeur dans
une erreur. Valeurs canaris fictives.
"""

from __future__ import annotations

import logging

import pytest

from .outils import JETONS_PERSONA, LIEN, USER, VALEURS, charger, horloge


def _modules():
    assemblage = charger("app.simulation_engine.assemblage")
    moteur = charger("app.simulation_engine.moteur")
    return assemblage, moteur


def _message(moteur, niveau: int = 5, type_scenario: str = "reseau_social"):
    msg = moteur.generer_depuis_gabarit(
        USER, type_scenario, niveau, "fr", simulation_id="sim-assemblage",
        jetons_autorises=JETONS_PERSONA, horloge=horloge)
    assert msg.tokens_used, "il faut un message avec jetons"
    return msg


def _valeurs(msg) -> dict[str, str]:
    return {j: VALEURS[j] for j in msg.tokens_used}


def test_tokens_and_link_are_replaced() -> None:
    a, m = _modules()
    msg = _message(m)
    envoi = a.assembler(msg, _valeurs(msg), LIEN)
    texte = envoi.objet + envoi.corps
    assert "<USER_" not in texte and "{lien_entrainement}" not in texte
    assert LIEN in envoi.corps
    assert any(VALEURS[j] in texte for j in msg.tokens_used)
    assert (envoi.expediteur_nom, envoi.expediteur_domaine) == (
        msg.sender_display, msg.sender_domain)


def test_input_message_is_left_unchanged() -> None:
    a, m = _modules()
    msg = _message(m)
    avant = msg.model_dump_json()
    a.assembler(msg, _valeurs(msg), LIEN)
    assert msg.model_dump_json() == avant and "Canari" not in avant


def test_extra_values_for_unused_tokens_are_ignored() -> None:
    a, m = _modules()
    msg = _message(m)
    envoi = a.assembler(msg, dict(VALEURS), LIEN)
    for j in set(JETONS_PERSONA) - set(msg.tokens_used):
        assert VALEURS[j] not in envoi.objet + envoi.corps


def _refus(a, msg, valeurs, lien, motif: str) -> str:
    with pytest.raises(a.AssemblageRefuse) as info:
        a.assembler(msg, valeurs, lien)
    assert info.value.motif == motif
    texte = str(info.value) + repr(info.value)
    for v in VALEURS.values():
        assert v not in texte, "une valeur apparaît dans l'erreur"
    return texte


def test_missing_value_refused() -> None:
    a, m = _modules()
    msg = _message(m)
    valeurs = _valeurs(msg)
    valeurs.pop(msg.tokens_used[0])
    _refus(a, msg, valeurs, LIEN, "jeton_manquant")


def test_value_leaving_a_token_refused() -> None:
    a, m = _modules()
    msg = _message(m)
    valeurs = _valeurs(msg)
    valeurs[msg.tokens_used[0]] = "Canari <USER_EMAIL>"
    _refus(a, msg, valeurs, LIEN, "jeton_restant")


@pytest.mark.parametrize("cle", ["<OTHER_PERSON_1>", "<OTHER_EMAIL_2>"])
def test_third_party_values_refused(cle: str) -> None:
    a, m = _modules()
    msg = _message(m)
    valeurs = _valeurs(msg) | {cle: "Tiers Fictif"}
    _refus(a, msg, valeurs, LIEN, "jeton_tiers")


@pytest.mark.parametrize("cle", ["<USER_IBAN>", "USER_PERSON", "nom"])
def test_unknown_keys_refused(cle: str) -> None:
    a, m = _modules()
    msg = _message(m)
    _refus(a, msg, _valeurs(msg) | {cle: "x"}, LIEN, "jeton_inconnu")


@pytest.mark.parametrize("valeur", ["Canari\r\nBcc: tiers@exemple.test", "Canari\nFictif",
                                    "Canari\x00", ""])
def test_values_with_control_characters_refused(valeur: str) -> None:
    a, m = _modules()
    msg = _message(m)
    valeurs = _valeurs(msg)
    valeurs[msg.tokens_used[0]] = valeur
    _refus(a, msg, valeurs, LIEN, "valeur_invalide")


@pytest.mark.parametrize("lien", ["", "javascript:alert(1)", "ftp://app.exemple.test/x",
                                  "https://app.exemple.test/a b", "https://app.exemple.test/\n"])
def test_invalid_training_link_refused(lien: str) -> None:
    a, m = _modules()
    msg = _message(m)
    _refus(a, msg, _valeurs(msg), lien, "lien_invalide")


def test_level_one_needs_no_value() -> None:
    a, m = _modules()
    msg = m.generer_depuis_gabarit(USER, "colis", 1, "en", simulation_id="sim-n1",
                                   jetons_autorises=(), horloge=horloge)
    envoi = a.assembler(msg, {}, LIEN)
    assert envoi.corps.count(LIEN) == 1


def test_nothing_is_logged_or_printed(caplog: pytest.LogCaptureFixture,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    a, m = _modules()
    msg = _message(m)
    with caplog.at_level(logging.DEBUG):
        a.assembler(msg, _valeurs(msg), LIEN)
        valeurs = _valeurs(msg)
        valeurs.pop(msg.tokens_used[0])
        with pytest.raises(a.AssemblageRefuse):
            a.assembler(msg, valeurs, LIEN)
    assert caplog.records == []
    sortie = capsys.readouterr()
    assert sortie.out == "" and sortie.err == ""
