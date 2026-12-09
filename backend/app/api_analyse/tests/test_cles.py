"""Clés dédiées de l'espace d'analyse : jamais de valeur par défaut."""

from __future__ import annotations

import base64

import pytest
from cryptography.exceptions import InvalidTag

from app.persona.stockage import DepotPersona

from ..cles import (
    VAR_CHIFFREMENT,
    VAR_PERSONA,
    CleManquante,
    charger_cles,
)
from .conftest import USER

AUTRE = "00000000-0000-0000-0000-00000000b002"


def _cle(octet: int, n: int = 32) -> str:
    return base64.urlsafe_b64encode(bytes([octet]) * n).decode()


def _env(**surcharges: str) -> dict[str, str]:
    env = {VAR_CHIFFREMENT: _cle(1), VAR_PERSONA: _cle(2)}
    env.update(surcharges)
    return env


def test_noms_des_variables() -> None:
    assert VAR_CHIFFREMENT == "ANALYSE_ENCRYPTION_KEY"
    assert VAR_PERSONA == "PERSONA_HMAC_KEY"


@pytest.mark.parametrize("variable", ["ANALYSE_ENCRYPTION_KEY", "PERSONA_HMAC_KEY"])
def test_cle_absente_refusee(variable: str) -> None:
    env = _env()
    del env[variable]
    with pytest.raises(CleManquante) as erreur:
        charger_cles(env)
    assert erreur.value.variable == variable


@pytest.mark.parametrize("valeur", ["", "pas-du-base64!!", _cle(3, 16)])
def test_cle_invalide_ou_trop_courte_refusee(valeur: str) -> None:
    with pytest.raises(CleManquante):
        charger_cles(_env(ANALYSE_ENCRYPTION_KEY=valeur))
    with pytest.raises(CleManquante):
        charger_cles(_env(PERSONA_HMAC_KEY=valeur))


def test_le_message_ne_contient_pas_la_valeur() -> None:
    with pytest.raises(CleManquante) as erreur:
        charger_cles(_env(PERSONA_HMAC_KEY=_cle(9, 8)))
    assert _cle(9, 8) not in str(erreur.value)


def test_chiffrement_aller_retour_lie_au_proprietaire_et_a_la_finalite() -> None:
    cles = charger_cles(_env())
    chiffre = cles.chiffreur.encrypt(USER, {"a": 1}, "but")
    assert '"a"' not in chiffre
    assert cles.chiffreur.decrypt(USER, chiffre, "but") == {"a": 1}
    with pytest.raises(InvalidTag):
        cles.chiffreur.decrypt(AUTRE, chiffre, "but")
    with pytest.raises(InvalidTag):
        cles.chiffreur.decrypt(USER, chiffre, "autre-but")


def test_chiffreur_compatible_avec_le_depot_persona() -> None:
    DepotPersona(charger_cles(_env()).chiffreur)


def test_cle_persona_par_utilisateur_stable_et_distincte() -> None:
    cles = charger_cles(_env())
    assert cles.cle_persona(USER) == cles.cle_persona(USER)
    assert cles.cle_persona(USER) != cles.cle_persona(AUTRE)
    assert len(cles.cle_persona(USER)) >= 32
    assert charger_cles(_env(PERSONA_HMAC_KEY=_cle(4))).cle_persona(USER) != cles.cle_persona(USER)
